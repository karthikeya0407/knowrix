"""Keyword (sparse) search end to end: upload, process, then `POST /search` with
`retriever: sparse` through the real PostgreSQL full-text index and BM25 query."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.main import create_app
from app.models import Role, User

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
SEARCH = "/api/v1/search"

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


def _make_app(settings: Settings, upload_dir: Path) -> FastAPI:
    settings = settings.model_copy(
        update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8, "search_default_top_k": 5}
    )
    application = create_app(settings, storage=LocalFileStorage(upload_dir))

    async def make_admin(email: str, session: SessionDep) -> None:
        admin_role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=admin_role))
        await session.commit()

    application.add_api_route("/test/admins/{email}", make_admin, methods=["POST"])
    return application


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> Iterator[TestClient]:
    app = _make_app(test_settings, tmp_path / "uploads")
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as test:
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


def _search(client: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = client.post(SEARCH, headers=headers, json={"retriever": "sparse", **body})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def owner(client: TestClient) -> dict[str, Any]:
    """A user with three documents: settings and holidays (Markdown), expenses (text)."""
    email, headers = _login(client)
    return {
        "email": email,
        "headers": headers,
        "settings": _upload(client, headers, "settings.md", SETTINGS_DOC),
        "holidays": _upload(client, headers, "holidays.md", HOLIDAYS),
        "expenses": _upload(client, headers, "expenses.txt", EXPENSES),
    }


def test_exact_names_and_codes_are_found_first(client: TestClient, owner: dict[str, Any]) -> None:
    by_name = _search(client, owner["headers"], query="KNOWRIX_MAX_UPLOAD_BYTES")
    by_code = _search(client, owner["headers"], query="what does TD-075 say?")

    assert by_name["retriever"] == "sparse"
    assert by_name["model"] is None
    assert by_name["ranking"] == {"method": "bm25", "k1": 1.2, "b": 0.75}
    assert set(by_name["timings_ms"]) == {"analysis", "search", "total"}
    assert "KNOWRIX_MAX_UPLOAD_BYTES" in by_name["results"][0]["content"]
    assert by_name["results"][0]["document_id"] == owner["settings"]
    assert "TD-075" in by_code["results"][0]["content"]
    for body in (by_name, by_code):
        results = body["results"]
        assert [result["rank"] for result in results] == list(range(1, len(results) + 1))
        scores = [result["score"] for result in results]
        assert scores == sorted(scores, reverse=True)
        assert all(score > 0 for score in scores)


def test_rare_words_count_more_than_common_ones(client: TestClient) -> None:
    # Four one-chunk documents of the same length: "holiday" is in three, "receipt" in one.
    # With the same count and length, BM25 ranks the rarer word's chunk first.
    _, headers = _login(client)
    texts = [
        "Holiday plans are shared with the whole team every spring.",
        "Holiday requests go to the team lead two weeks ahead.",
        "Holiday pay follows the national rules for every employee.",
        "Receipt copies are kept with each claim for seven years.",
    ]
    ids = [_upload(client, headers, f"note-{i}.txt", body) for i, body in enumerate(texts)]

    results = _search(client, headers, query="holiday receipt")["results"]

    assert [r["document_id"] for r in results][0] == ids[3]
    assert {r["document_id"] for r in results} == set(ids)


def test_quoted_phrases_must_appear_word_for_word(
    client: TestClient, owner: dict[str, Any]
) -> None:
    scattered = _upload(client, owner["headers"], "policy.txt", "Every holiday is paid in full.")

    loose = _search(client, owner["headers"], query="paid holiday", top_k=20)["results"]
    exact = _search(client, owner["headers"], query='"paid holiday"', top_k=20)["results"]

    assert scattered in {result["document_id"] for result in loose}
    assert exact
    assert all("paid holiday" in result["content"] for result in exact)
    assert scattered not in {result["document_id"] for result in exact}


def test_questions_without_searchable_words_find_nothing(
    client: TestClient, owner: dict[str, Any]
) -> None:
    assert _search(client, owner["headers"], query="the and of")["results"] == []
    # Characters that are operators in PostgreSQL text-search queries are only text here.
    for query in ["!&|():*", "it's \\ back:*slash", '"', '""', "receipt & !holiday"]:
        _search(client, owner["headers"], query=query)


def test_filters_versions_and_deletion_limit_what_is_found(
    client: TestClient, owner: dict[str, Any]
) -> None:
    headers = owner["headers"]
    query = "receipt holiday KNOWRIX_MAX_UPLOAD_BYTES"
    only_holidays = _search(
        client, headers, query=query, filters={"document_ids": [owner["holidays"]]}
    )
    text_files = _search(client, headers, query=query, filters={"content_types": ["text/plain"]})
    assert {r["document_id"] for r in only_holidays["results"]} == {owner["holidays"]}
    assert {r["content_type"] for r in text_files["results"]} == {"text/plain"}

    # A new version without the code replaces the old one in search.
    new_version = client.post(
        f"/api/v1/documents/{owner['settings']}/versions",
        headers=headers,
        files={"file": ("settings.md", b"# Upload limits\n\nThe default is 25 MB.\n")},
    )
    assert new_version.status_code == 201, new_version.text
    assert _search(client, headers, query="TD-075")["results"] == []

    client.delete(f"/api/v1/documents/{owner['expenses']}", headers=headers)
    assert _search(client, headers, query="receipt")["results"] == []


def test_users_only_find_their_own_documents_and_scores_ignore_others(
    client: TestClient, owner: dict[str, Any]
) -> None:
    before = _search(client, owner["headers"], query="receipt")["results"]
    other_email, other = _login(client)
    theirs = _upload(
        client, other, "receipts.txt", "Receipt rules. A receipt, a receipt, a receipt."
    )

    after = _search(client, owner["headers"], query="receipt")["results"]
    asked = _search(client, owner["headers"], query="receipt", filters={"document_ids": [theirs]})
    client.post(f"/test/admins/{other_email}")
    admin = _search(client, other, query="receipt", top_k=50)["results"]

    # The other user's documents are not found, and their words do not change the scores.
    assert [(r["chunk_id"], r["score"]) for r in after] == [
        (r["chunk_id"], r["score"]) for r in before
    ]
    assert asked["results"] == []
    assert {owner["expenses"], theirs} <= {r["document_id"] for r in admin}


def test_min_score_and_unknown_retrievers_are_refused(
    client: TestClient, owner: dict[str, Any]
) -> None:
    for body in [
        {"query": "receipt", "retriever": "sparse", "min_score": 0.2},
        {"query": "receipt", "retriever": "hybrid"},
    ]:
        response = client.post(SEARCH, headers=owner["headers"], json=body)
        assert response.status_code == 422, body
    assert client.post(SEARCH, json={"query": "receipt", "retriever": "sparse"}).status_code == 401


@pytest.mark.anyio
async def test_the_database_makes_identifiers_searchable(session: AsyncSession) -> None:
    identifiers = await session.scalar(
        text("SELECT knowrix_identifiers('See TD-075, KNOWRIX_SEARCH_DEFAULT_TOP_K and v1.5.')")
    )
    words = await session.scalar(
        text("SELECT ARRAY(SELECT lexeme FROM unnest(knowrix_search_vector('Embeddings TD-075')))")
    )

    assert identifiers == "td075 knowrixsearchdefaulttopk v15"
    assert set(words) == {"embed", "td", "-075", "td075"}


@pytest.mark.anyio
async def test_keyword_matches_can_use_the_gin_index(session: AsyncSession) -> None:
    await session.execute(text("SET LOCAL enable_seqscan = off"))
    plan = await session.execute(
        text("EXPLAIN SELECT id FROM chunks WHERE search_vector @@ 'td075'::tsquery")
    )

    assert "ix_chunks_search_vector" in "\n".join(row[0] for row in plan)
