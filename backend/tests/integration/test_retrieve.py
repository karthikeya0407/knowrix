"""`POST /api/v1/search/retrieve` end to end: hybrid search over the real database, then
reranking, with the stand-in embedding model and the word-overlap stand-in reranker."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.main import create_app
from app.retrieval.rerank import RerankError
from app.services.search import SEARCH_UNAVAILABLE

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
RETRIEVE = "/api/v1/search/retrieve"

HOLIDAYS = """# Holidays

Everyone gets 25 days of paid holiday each year. Holidays must be requested two weeks in
advance, and the team lead approves holiday requests within three working days.
"""

EXPENSES = """Expenses

Travel costs are paid back within 30 days. Keep every receipt and upload it with the expense
claim. Taxis need a reason, and flights must be economy class.
"""

SETTINGS_DOC = """# Upload limits

Set KNOWRIX_MAX_UPLOAD_BYTES to change the largest accepted file. The default is 25 MB.
"""


class BrokenReranker:
    name = "broken"

    def score(self, query, texts):
        raise RerankError("could not load the reranking model 'x': ConnectError")


def _make_app(settings: Settings, upload_dir: Path, reranker: Any = None) -> FastAPI:
    settings = settings.model_copy(
        update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8, "search_default_top_k": 3}
    )
    return create_app(settings, storage=LocalFileStorage(upload_dir), reranker=reranker)


def _client(app: FastAPI) -> TestClient:
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> Iterator[TestClient]:
    with _client(_make_app(test_settings, tmp_path / "uploads")) as test:
        yield test


def _login(client: TestClient) -> dict[str, str]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, content: str) -> str:
    response = client.post(
        "/api/v1/documents/upload", headers=headers, files={"file": (name, content.encode())}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _post(client: TestClient, path: str, headers: dict[str, str], **body: Any) -> dict:
    response = client.post(path, headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def owner(client: TestClient) -> dict[str, Any]:
    headers = _login(client)
    return {
        "headers": headers,
        "holidays": _upload(client, headers, "holidays.md", HOLIDAYS),
        "expenses": _upload(client, headers, "expenses.txt", EXPENSES),
        "settings": _upload(client, headers, "settings.md", SETTINGS_DOC),
    }


def test_retrieve_reranks_the_hybrid_candidates(client: TestClient, owner: dict[str, Any]) -> None:
    headers = owner["headers"]
    query = "keep every receipt with the expense claim"
    body = _post(client, RETRIEVE, headers, query=query, top_k=3)
    hybrid = _post(client, "/api/v1/search/hybrid", headers, query=query, top_k=20)

    assert body["retriever"] == "hybrid"
    assert body["reranking"]["model"] == "word-overlap-v1"
    assert 0 < body["reranking"]["candidates"] <= 20
    assert body["fusion"]["method"] == "rrf"
    assert {"hybrid_total", "rerank", "total"} <= set(body["timings_ms"])
    results = body["results"]
    assert len(results) == 3
    assert [r["rank"] for r in results] == [1, 2, 3]
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert "receipt" in results[0]["content"]
    # Each result keeps its fused place, and the reranker's score is the share of question
    # words in the chunk (the stand-in).
    fused_rank = {r["chunk_id"]: r["rank"] for r in hybrid["results"]}
    for result in results:
        assert result["sources"]["hybrid"]["rank"] == fused_rank[result["chunk_id"]]
        assert 0 <= result["score"] <= 1


def test_reranking_can_be_switched_off_or_limited(
    client: TestClient, owner: dict[str, Any]
) -> None:
    headers = owner["headers"]
    query = "holiday requests and receipts"
    off = _post(client, RETRIEVE, headers, query=query, rerank={"enabled": False})
    hybrid = _post(client, "/api/v1/search/hybrid", headers, query=query)
    assert off["reranking"] is None
    assert [r["chunk_id"] for r in off["results"]] == [r["chunk_id"] for r in hybrid["results"]]

    few = _post(client, RETRIEVE, headers, query=query, top_k=2, rerank={"candidates": 4})
    assert few["reranking"]["candidates"] <= 4
    assert len(few["results"]) == 2
    assert all(r["sources"]["hybrid"]["rank"] <= 4 for r in few["results"])


def test_retrieve_keeps_the_visibility_rule_and_filters(
    client: TestClient, owner: dict[str, Any]
) -> None:
    headers = owner["headers"]
    query = "receipt holiday upload"
    filtered = _post(
        client, RETRIEVE, headers, query=query, filters={"document_ids": [owner["holidays"]]}
    )
    assert {r["document_id"] for r in filtered["results"]} == {owner["holidays"]}

    other = _login(client)
    theirs = _upload(client, other, "theirs.txt", "Receipt rules: every receipt counts.")
    mine = _post(client, RETRIEVE, headers, query=query, top_k=50)["results"]
    assert theirs not in {r["document_id"] for r in mine}


def test_retrieve_requests_are_checked(client: TestClient, owner: dict[str, Any]) -> None:
    for body in [
        {"query": "  "},
        {"query": "x", "rerank": {"candidates": 0}},
        {"query": "x", "rerank": {"model": "other"}},
        {"query": "x", "min_score": 0.2},
    ]:
        response = client.post(RETRIEVE, headers=owner["headers"], json=body)
        assert response.status_code == 422, body
    assert client.post(RETRIEVE, json={"query": "receipt"}).status_code == 401


def test_retrieve_answers_503_when_the_reranker_cannot_be_used(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    app = _make_app(test_settings, tmp_path / "uploads", reranker=BrokenReranker())
    with _client(app) as client:
        headers = _login(client)
        _upload(client, headers, "expenses.txt", EXPENSES)
        broken = client.post(RETRIEVE, headers=headers, json={"query": "receipt"})
        # Switched off, the reranker is not used, so the search still works.
        off = client.post(
            RETRIEVE, headers=headers, json={"query": "receipt", "rerank": {"enabled": False}}
        )

    assert broken.status_code == 503
    assert broken.json()["error"]["message"] == SEARCH_UNAVAILABLE
    assert off.status_code == 200
