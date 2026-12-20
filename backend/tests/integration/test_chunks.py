"""Chunks, end to end against the real PostgreSQL: made while processing, listed, previewed
with other settings, replaced when processed again and removed with their document.

Chunks are small here (40 tokens), so short test documents still give several of them.
"""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.main import create_app
from app.models import Chunk
from tests.pdf_factory import Page, Text, make_pdf

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1/documents"
SIZE = 40
OVERLAP = 8

GUIDE = """# Holidays

Everyone gets 25 days of paid holiday each year. Unused days can be moved to the next year,
but only up to five days. Holidays must be requested two weeks in advance. The team lead
approves requests within three working days. Public holidays are not counted.

# Expenses

Travel is paid back within 30 days. Keep every receipt and upload it with the claim. Meals
are paid back up to a daily limit. Taxis need a reason. Flights must be economy class unless
the trip is longer than eight hours.

| Item | Limit |
| --- | --- |
| Hotel | 150 |
| Meals | 40 |
"""


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def app(migrated_database: None, test_settings: Settings, upload_dir: Path) -> FastAPI:
    settings = test_settings.model_copy(
        update={"chunk_size_tokens": SIZE, "chunk_overlap_tokens": OVERLAP}
    )
    application = create_app(settings, storage=LocalFileStorage(upload_dir))

    # Test-only route: how many chunks a version has, also after its document is deleted.
    async def chunk_count(version_id: uuid.UUID, session: SessionDep) -> int:
        query = select(func.count()).where(Chunk.document_version_id == version_id)
        return await session.scalar(query) or 0

    application.add_api_route("/test/chunk-count/{version_id}", chunk_count)
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as test:
        yield test


@pytest.fixture
def headers(client: TestClient) -> dict[str, str]:
    return _login_as_new_user(client)


def _login_as_new_user(client: TestClient) -> dict[str, str]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, data: bytes) -> str:
    response = client.post(f"{API}/upload", headers=headers, files={"file": (name, data)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _chunks(client: TestClient, headers: dict[str, str], document_id: str, **params: int):
    return client.get(f"{API}/{document_id}/chunks", headers=headers, params=params)


def _whole_text(client: TestClient, headers: dict[str, str], document_id: str) -> str:
    """The version's whole text, rebuilt from its blocks (joined by blank lines)."""
    blocks = client.get(f"{API}/{document_id}/content", headers=headers).json()["blocks"]
    return "\n\n".join(block["text"] for block in blocks)


def _version_id(client: TestClient, headers: dict[str, str], document_id: str) -> str:
    return client.get(f"{API}/{document_id}", headers=headers).json()["versions"][-1]["id"]


def test_processing_splits_the_text_into_chunks_that_point_back_to_it(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", GUIDE.encode())

    response = _chunks(client, headers, document_id)

    assert response.status_code == 200
    body = response.json()
    assert body["version_number"] == 1
    assert body["chunking"] == {
        "strategy": "recursive",
        "chunk_size_tokens": SIZE,
        "chunk_overlap_tokens": OVERLAP,
        "metadata_aware": True,
        "token_counter": "approximate-v1",
    }
    chunks = body["chunks"]
    assert body["total"] == len(chunks) > 2
    assert [chunk["chunk_index"] for chunk in chunks] == list(range(len(chunks)))
    text = _whole_text(client, headers, document_id)
    for chunk in chunks:
        assert chunk["content"] == text[chunk["start_char"] : chunk["end_char"]]
        assert 0 < chunk["token_count"] <= SIZE
    # Metadata-aware: no chunk mixes the two sections, and the small table is never split.
    assert {chunk["metadata"]["section"] for chunk in chunks} == {"Holidays", "Expenses"}
    assert chunks[0]["content"].startswith("Holidays")
    assert "Hotel | 150\nMeals | 40" in chunks[-1]["content"]
    content = client.get(f"{API}/{document_id}/content", headers=headers).json()
    assert content["metadata"]["chunk_count"] == len(chunks)


def test_pdf_chunks_know_their_pages(client: TestClient, headers: dict[str, str]) -> None:
    pages = [Page([Text(f"Text on page {number}.", 72, 700)]) for number in (1, 2, 3)]
    document_id = _upload(client, headers, "pages.pdf", make_pdf(pages))

    [chunk] = _chunks(client, headers, document_id).json()["chunks"]

    assert chunk["page_number"] == 1
    assert chunk["metadata"]["pages"] == [1, 2, 3]


def test_chunks_are_paged(client: TestClient, headers: dict[str, str]) -> None:
    document_id = _upload(client, headers, "guide.md", GUIDE.encode())
    every = _chunks(client, headers, document_id).json()["chunks"]

    page = _chunks(client, headers, document_id, limit=2, offset=1).json()

    assert (page["limit"], page["offset"], page["total"]) == (2, 1, len(every))
    assert page["chunks"] == every[1:3]


def test_processing_again_replaces_the_chunks(client: TestClient, headers: dict[str, str]) -> None:
    document_id = _upload(client, headers, "guide.md", GUIDE.encode())
    before = _chunks(client, headers, document_id).json()

    client.post(f"{API}/{document_id}/process", headers=headers)

    after = _chunks(client, headers, document_id).json()
    assert after["total"] == before["total"]
    assert [c["content"] for c in after["chunks"]] == [c["content"] for c in before["chunks"]]


def test_failed_processing_removes_the_old_chunks(
    client: TestClient, headers: dict[str, str], upload_dir: Path
) -> None:
    document_id = _upload(client, headers, "notes.txt", b"Some notes.")
    version_id = _version_id(client, headers, document_id)
    assert client.get(f"/test/chunk-count/{version_id}").json() == 1
    for stored in upload_dir.rglob("*.txt"):
        stored.unlink()

    client.post(f"{API}/{document_id}/process", headers=headers)

    assert client.get(f"/test/chunk-count/{version_id}").json() == 0
    response = _chunks(client, headers, document_id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_deleting_a_document_deletes_its_chunks(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", GUIDE.encode())
    version_id = _version_id(client, headers, document_id)

    client.delete(f"{API}/{document_id}", headers=headers)

    assert client.get(f"/test/chunk-count/{version_id}").json() == 0


def test_preview_tries_other_settings_without_changing_the_stored_chunks(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", GUIDE.encode())
    stored = _chunks(client, headers, document_id).json()

    response = client.post(
        f"{API}/{document_id}/chunks/preview",
        headers=headers,
        params={"limit": 3},
        json={
            "strategy": "fixed",
            "chunk_size_tokens": 32,
            "chunk_overlap_tokens": 0,
            "metadata_aware": False,
        },
    )

    assert response.status_code == 200
    preview = response.json()
    assert preview["chunking"]["strategy"] == "fixed"
    metrics = preview["metrics"]
    assert metrics["chunk_count"] == preview["total"]
    # Fixed chunks are exactly 32 tokens, cut anywhere (the stored ones are not).
    assert preview["chunks"][0]["token_count"] == 32
    assert (metrics["tokens_max"], metrics["over_limit"], metrics["coverage"]) == (32, 0, 1.0)
    assert len(preview["chunks"]) == 3
    assert _chunks(client, headers, document_id).json() == stored


@pytest.mark.parametrize(
    "settings",
    [
        {"chunk_size_tokens": 64, "chunk_overlap_tokens": 64},
        {"chunk_size_tokens": 8},
        {"strategy": "paragraphs"},
    ],
)
def test_preview_refuses_impossible_settings(
    client: TestClient, headers: dict[str, str], settings: dict[str, Any]
) -> None:
    document_id = _upload(client, headers, "notes.txt", b"Some notes.")

    response = client.post(f"{API}/{document_id}/chunks/preview", headers=headers, json=settings)

    assert response.status_code == 422


def test_chunks_of_someone_elses_document_are_not_found(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "notes.txt", b"Some notes.")
    stranger = _login_as_new_user(client)

    assert _chunks(client, stranger, document_id).status_code == 404
    preview = client.post(f"{API}/{document_id}/chunks/preview", headers=stranger, json={})
    assert preview.status_code == 404
    assert _chunks(client, {}, document_id).status_code == 401
