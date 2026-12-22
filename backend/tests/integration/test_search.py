"""`POST /api/v1/search` end to end: upload, process, embed, then search through the real
database and HNSW query, with the stand-in model (no download)."""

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
SEARCH = "/api/v1/search"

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
        update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8, "search_default_top_k": 3}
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
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, upload_dir: Path
) -> Iterator[TestClient]:
    with _client(_make_app(test_settings, upload_dir)) as test:
        yield test


def _login(client: TestClient) -> tuple[str, dict[str, str]]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return email, {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, text: str) -> str:
    response = client.post(
        "/api/v1/documents/upload", headers=headers, files={"file": (name, text.encode())}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _search(client: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = client.post(SEARCH, headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def owner(client: TestClient) -> dict[str, Any]:
    """A user with two documents: holidays (Markdown) and expenses (text)."""
    email, headers = _login(client)
    return {
        "email": email,
        "headers": headers,
        "holidays": _upload(client, headers, "holidays.md", HOLIDAYS),
        "expenses": _upload(client, headers, "expenses.txt", EXPENSES),
    }


def test_search_returns_the_closest_chunks_with_their_source(
    client: TestClient, owner: dict[str, Any]
) -> None:
    body = _search(client, owner["headers"], query="receipt for the expense claim", top_k=5)

    assert body["retriever"] == "dense"
    assert body["model"] == {"model": "hashing-v1", "version": "1", "dimensions": 256}
    assert body["top_k"] == 5
    assert set(body["timings_ms"]) == {"embedding", "search", "total"}
    results = body["results"]
    best = results[0]
    assert best["document_id"] == owner["expenses"]
    assert (best["filename"], best["content_type"], best["version_number"]) == (
        "expenses.txt",
        "text/plain",
        1,
    )
    assert "receipt" in best["content"]
    assert best["start_char"] is not None and best["end_char"] > best["start_char"]
    assert best["token_count"] > 0
    assert [result["rank"] for result in results] == list(range(1, len(results) + 1))
    scores = [result["score"] for result in results]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= score <= 1 for score in scores)


def test_top_k_limits_the_results_and_has_a_server_default(
    client: TestClient, owner: dict[str, Any]
) -> None:
    assert len(_search(client, owner["headers"], query="holiday", top_k=1)["results"]) == 1
    default = _search(client, owner["headers"], query="holiday")
    assert default["top_k"] == 3
    assert len(default["results"]) == 3


def test_low_scores_can_be_left_out(client: TestClient, owner: dict[str, Any]) -> None:
    every = _search(client, owner["headers"], query="holiday requests", top_k=10)["results"]
    cutoff = every[0]["score"]

    kept = _search(client, owner["headers"], query="holiday requests", top_k=10, min_score=cutoff)

    assert kept["results"]
    assert all(result["score"] >= cutoff for result in kept["results"])
    assert len(kept["results"]) < len(every)


def test_filters_limit_documents_and_file_types(client: TestClient, owner: dict[str, Any]) -> None:
    query = "receipt for the expense claim"
    only_holidays = _search(
        client, owner["headers"], query=query, filters={"document_ids": [owner["holidays"]]}
    )
    markdown = _search(
        client, owner["headers"], query=query, filters={"content_types": ["text/markdown"]}
    )
    nothing = _search(
        client, owner["headers"], query=query, filters={"document_ids": [str(uuid.uuid4())]}
    )

    assert {r["document_id"] for r in only_holidays["results"]} == {owner["holidays"]}
    assert {r["content_type"] for r in markdown["results"]} == {"text/markdown"}
    assert nothing["results"] == []


def test_users_only_find_their_own_documents_and_administrators_find_all(
    client: TestClient, owner: dict[str, Any]
) -> None:
    other_email, other = _login(client)
    theirs = _upload(client, other, "theirs.md", HOLIDAYS)

    own = _search(client, owner["headers"], query="paid holiday", top_k=20)["results"]
    # Asking for the other user's document by ID finds nothing either.
    asked = _search(
        client, owner["headers"], query="paid holiday", filters={"document_ids": [theirs]}
    )
    client.post(f"/test/admins/{other_email}")
    # Limited to the two documents: other tests in the same database add similar ones.
    both = {"document_ids": [owner["holidays"], theirs]}
    admin = _search(client, other, query="paid holiday", top_k=20, filters=both)["results"]

    assert {r["document_id"] for r in own} <= {owner["holidays"], owner["expenses"]}
    assert asked["results"] == []
    assert {owner["holidays"], theirs} <= {r["document_id"] for r in admin}


def test_deleted_documents_are_no_longer_found(client: TestClient, owner: dict[str, Any]) -> None:
    client.delete(f"/api/v1/documents/{owner['expenses']}", headers=owner["headers"])

    results = _search(client, owner["headers"], query="receipt for the expense claim")["results"]

    assert all(result["document_id"] != owner["expenses"] for result in results)


def test_search_needs_a_login_and_a_valid_request(client: TestClient) -> None:
    _, headers = _login(client)

    assert client.post(SEARCH, json={"query": "holiday"}).status_code == 401
    for body in [
        {"query": "   "},
        {"query": "holiday", "top_k": 0},
        {"query": "holiday", "top_k": 51},
        {"query": "holiday", "filters": {"content_types": ["image/png"]}},
        {"query": "holiday", "owner_id": str(uuid.uuid4())},
        {},
    ]:
        response = client.post(SEARCH, headers=headers, json=body)
        assert response.status_code == 422, body
        assert response.json()["error"]["code"] == "validation_error"


def test_search_with_nothing_uploaded_finds_nothing(client: TestClient) -> None:
    _, headers = _login(client)

    assert _search(client, headers, query="holiday")["results"] == []


def test_search_answers_503_when_the_model_cannot_be_loaded(
    migrated_database: None, test_settings: Settings, upload_dir: Path
) -> None:
    with _client(_make_app(test_settings, upload_dir, UnavailableModel())) as client:
        _, headers = _login(client)
        response = client.post(SEARCH, headers=headers, json={"query": "holiday"})

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "service_unavailable",
        "message": SEARCH_UNAVAILABLE,
        "request_id": response.json()["error"]["request_id"],
        "details": [],
    }
