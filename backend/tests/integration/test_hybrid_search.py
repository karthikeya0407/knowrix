"""`POST /api/v1/search/hybrid` end to end: dense and sparse search over the real database at
the same time (two sessions), fused, with the stand-in embedding model (no download)."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.embeddings.base import EmbeddingError, EmbeddingSpec
from app.embeddings.hashing import HashingEmbeddingModel
from app.main import create_app
from app.models import Role, User
from app.services.search import SEARCH_UNAVAILABLE

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
HYBRID = "/api/v1/search/hybrid"

SETTINGS_DOC = """# Upload limits

Set KNOWRIX_MAX_UPLOAD_BYTES to change the largest accepted file. The default is 25 MB.

# Decisions

TD-075 explains why dense retrieval runs in its own service.
"""

HOLIDAYS = """# Holidays

Everyone gets 25 days of paid holiday each year. Holidays must be requested two weeks in
advance, and the team lead approves holiday requests within three working days.
"""

EXPENSES = """Expenses

Travel costs are paid back within 30 days. Keep every receipt and upload it with the expense
claim. Taxis need a reason, and flights must be economy class.
"""


class UnavailableModel(HashingEmbeddingModel):
    def spec(self) -> EmbeddingSpec:
        raise EmbeddingError("could not load the embedding model 'x': ConnectError")


def _make_app(settings: Settings, upload_dir: Path, embedder: Any = None) -> FastAPI:
    settings = settings.model_copy(
        update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8, "search_default_top_k": 5}
    )
    application = create_app(settings, storage=LocalFileStorage(upload_dir), embedder=embedder)

    async def make_admin(email: str, session: SessionDep) -> None:
        admin_role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=admin_role))
        await session.commit()

    application.add_api_route("/test/admins/{email}", make_admin, methods=["POST"])
    return application


def _client(app: FastAPI) -> TestClient:
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> Iterator[TestClient]:
    with _client(_make_app(test_settings, tmp_path / "uploads")) as test:
        yield test


def _login(client: TestClient) -> tuple[str, dict[str, str]]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return email, {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, content: str) -> str:
    response = client.post(
        "/api/v1/documents/upload", headers=headers, files={"file": (name, content.encode())}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _hybrid(client: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = client.post(HYBRID, headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def _single(client: TestClient, headers: dict[str, str], retriever: str, **body: Any) -> list:
    response = client.post("/api/v1/search", headers=headers, json={"retriever": retriever, **body})
    assert response.status_code == 200, response.text
    return response.json()["results"]


@pytest.fixture
def owner(client: TestClient) -> dict[str, Any]:
    email, headers = _login(client)
    return {
        "email": email,
        "headers": headers,
        "settings": _upload(client, headers, "settings.md", SETTINGS_DOC),
        "holidays": _upload(client, headers, "holidays.md", HOLIDAYS),
        "expenses": _upload(client, headers, "expenses.txt", EXPENSES),
    }


def test_hybrid_fuses_both_retrievers_with_rrf(client: TestClient, owner: dict[str, Any]) -> None:
    headers = owner["headers"]
    query = "receipt for the expense claim"
    body = _hybrid(client, headers, query=query, top_k=5)
    dense = _single(client, headers, "dense", query=query, top_k=20)
    sparse = _single(client, headers, "sparse", query=query, top_k=20)

    assert body["retriever"] == "hybrid"
    assert body["model"] == {"model": "hashing-v1", "version": "1", "dimensions": 256}
    assert body["ranking"] == {"method": "bm25", "k1": 1.2, "b": 0.75}
    assert body["fusion"] == {
        "method": "rrf",
        "candidates": 20,
        "k": 60,
        "weights": {"dense": 1.0, "sparse": 1.0},
    }
    assert set(body["timings_ms"]) == {"dense", "sparse", "retrieval", "fusion", "total"}
    results = body["results"]
    assert 0 < len(results) <= 5
    assert [r["rank"] for r in results] == list(range(1, len(results) + 1))
    assert len({r["chunk_id"] for r in results}) == len(results)
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert "receipt" in results[0]["content"]

    # Each result's sources are exactly where each retriever placed it, and its score is
    # Σ 1 / (60 + rank) over those places.
    dense_rank = {r["chunk_id"]: r["rank"] for r in dense}
    sparse_rank = {r["chunk_id"]: r["rank"] for r in sparse}
    for result in results:
        sources = result["sources"]
        assert sources, result
        for name, ranks in (("dense", dense_rank), ("sparse", sparse_rank)):
            if name in sources:
                assert sources[name]["rank"] == ranks[result["chunk_id"]]
            else:
                assert result["chunk_id"] not in ranks
        expected = sum(1 / (60 + source["rank"]) for source in sources.values())
        assert result["score"] == pytest.approx(expected, abs=1e-7)


def test_fusion_can_be_configured_per_request(client: TestClient, owner: dict[str, Any]) -> None:
    headers = owner["headers"]
    query = "holiday requests KNOWRIX_MAX_UPLOAD_BYTES"

    weighted = _hybrid(client, headers, query=query, fusion={"method": "weighted"})
    assert weighted["fusion"]["method"] == "weighted"
    assert "k" not in weighted["fusion"]
    assert all(0 <= r["score"] <= 2 for r in weighted["results"])

    flat = _hybrid(client, headers, query=query, fusion={"rrf_k": 0, "candidates": 3})
    assert flat["fusion"]["k"] == 0 and flat["fusion"]["candidates"] == 3

    # Weight 0 leaves a retriever out entirely: the order is the keyword order.
    sparse_only = _hybrid(client, headers, query=query, fusion={"dense_weight": 0})
    assert sparse_only["model"] is None
    assert "dense" not in sparse_only["timings_ms"]
    assert [r["chunk_id"] for r in sparse_only["results"]] == [
        r["chunk_id"] for r in _single(client, headers, "sparse", query=query, top_k=5)
    ]
    assert all(set(r["sources"]) == {"sparse"} for r in sparse_only["results"])


def test_hybrid_keeps_the_visibility_rule_and_filters(
    client: TestClient, owner: dict[str, Any]
) -> None:
    headers = owner["headers"]
    query = "receipt holiday TD-075"
    only_holidays = _hybrid(
        client, headers, query=query, filters={"document_ids": [owner["holidays"]]}
    )
    text_files = _hybrid(client, headers, query=query, filters={"content_types": ["text/plain"]})
    assert {r["document_id"] for r in only_holidays["results"]} == {owner["holidays"]}
    assert {r["content_type"] for r in text_files["results"]} == {"text/plain"}

    other_email, other = _login(client)
    theirs = _upload(client, other, "theirs.txt", "Receipt rules: every receipt counts.")
    mine = _hybrid(client, headers, query=query, top_k=50)["results"]
    asked = _hybrid(client, headers, query=query, filters={"document_ids": [theirs]})
    client.post(f"/test/admins/{other_email}")
    admin = _hybrid(client, other, query=query, top_k=50)["results"]

    assert theirs not in {r["document_id"] for r in mine}
    assert asked["results"] == []
    assert {owner["expenses"], theirs} <= {r["document_id"] for r in admin}

    client.delete(f"/api/v1/documents/{owner['expenses']}", headers=headers)
    after = _hybrid(client, headers, query=query, top_k=50)["results"]
    assert owner["expenses"] not in {r["document_id"] for r in after}


def test_hybrid_requests_are_checked(client: TestClient, owner: dict[str, Any]) -> None:
    headers = owner["headers"]
    for body in [
        {"query": "   "},
        {"query": "x", "top_k": 51},
        {"query": "x", "retriever": "sparse"},
        {"query": "x", "fusion": {"method": "max"}},
        {"query": "x", "fusion": {"dense_weight": 0, "sparse_weight": 0}},
        {"query": "x", "fusion": {"candidates": 0}},
    ]:
        assert client.post(HYBRID, headers=headers, json=body).status_code == 422, body
    assert client.post(HYBRID, json={"query": "receipt"}).status_code == 401
    # Only common words: keyword search finds nothing, dense search still answers.
    assert _hybrid(client, headers, query="the and of")["results"]


def test_hybrid_answers_503_when_the_model_cannot_be_loaded(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    app = _make_app(test_settings, tmp_path / "uploads", embedder=UnavailableModel())
    with _client(app) as client:
        _, headers = _login(client)
        response = client.post(HYBRID, headers=headers, json={"query": "receipt"})

    assert response.status_code == 503
    assert response.json()["error"]["message"] == SEARCH_UNAVAILABLE
