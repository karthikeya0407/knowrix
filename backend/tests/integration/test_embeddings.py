"""Embeddings, end to end against the real PostgreSQL: made while processing, reported per
model, filled in by the backfill after a model change, searched with filters through the
HNSW index, and removed with their chunks.

The stand-in model (hashing) is used, so nothing is downloaded. Chunks are small (40 tokens)
so short documents still give several of them.
"""

import asyncio
import random
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.embeddings.backfill import backfill
from app.embeddings.base import EmbeddingError, EmbeddingSpec
from app.embeddings.hashing import HashingEmbeddingModel
from app.main import create_app
from app.models import Chunk, Document, DocumentStatus, Embedding
from app.repositories.embeddings import EmbeddingRepository, nearest_query
from app.services.ingestion import EMBEDDING_FAILED

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1/documents"

HOLIDAYS = """# Holidays

Everyone gets 25 days of paid holiday each year. Unused days can be moved to the next year,
but only up to five days. Holidays must be requested two weeks in advance. The team lead
approves requests within three working days. Public holidays are not counted.
"""

EXPENSES = """# Expenses

Travel is paid back within 30 days. Keep every receipt and upload it with the claim. Meals
are paid back up to a daily limit. Taxis need a reason. Flights must be economy class unless
the trip is longer than eight hours.
"""


class BrokenModel(HashingEmbeddingModel):
    """Gives vectors of the wrong size, as a misconfigured model might."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [vector[:-1] for vector in super().embed_documents(texts)]


class UnavailableModel(HashingEmbeddingModel):
    """Cannot be loaded, e.g. no network for the first download."""

    def spec(self) -> EmbeddingSpec:
        raise EmbeddingError("could not load the embedding model 'x': ConnectError")


def _make_app(settings: Settings, upload_dir: Path, embedder: Any = None) -> FastAPI:
    settings = settings.model_copy(update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8})
    application = create_app(settings, storage=LocalFileStorage(upload_dir), embedder=embedder)

    # Test-only routes: look at stored vectors, run the backfill, and search.
    async def vectors(version_id: uuid.UUID, session: SessionDep) -> dict[str, Any]:
        rows = (
            await session.execute(
                select(
                    Embedding.model_name,
                    Embedding.model_version,
                    Embedding.dimensions,
                    func.vector_norm(Embedding.embedding),
                )
                .join(Chunk, Chunk.id == Embedding.chunk_id)
                .where(Chunk.document_version_id == version_id)
            )
        ).all()
        chunks = await session.scalar(
            select(func.count()).where(Chunk.document_version_id == version_id)
        )
        return {
            "chunks": chunks,
            "vectors": [
                {"model": m, "version": v, "dimensions": d, "norm": n} for m, v, d, n in rows
            ],
        }

    async def run_backfill(request: Request, prune: bool = False) -> dict[str, Any]:
        state = request.app.state
        result = await backfill(state.database.session_factory, state.embedder, prune=prune)
        return {
            "versions": result.versions,
            "chunks": result.chunks,
            "pruned": result.pruned,
        }

    async def nearest(
        request: Request,
        session: SessionDep,
        q: str,
        owner: uuid.UUID | None = None,
        document: uuid.UUID | None = None,
        content_type: str | None = None,
    ) -> list[dict[str, Any]]:
        embedder = request.app.state.embedder
        found = await EmbeddingRepository(session).nearest(
            embedder.spec(),
            embedder.embed_query(q),
            5,
            owner,
            document_ids=[document] if document else None,
            content_types=[content_type] if content_type else None,
        )
        return [
            {"document_id": str(n.document_id), "content": n.chunk.content, "distance": n.distance}
            for n in found
        ]

    async def set_status(
        document_id: uuid.UUID, value: DocumentStatus, session: SessionDep
    ) -> None:
        await session.execute(
            update(Document).where(Document.id == document_id).values(status=value)
        )
        await session.commit()

    application.add_api_route("/test/set-status/{document_id}", set_status, methods=["POST"])
    application.add_api_route("/test/vectors/{version_id}", vectors)
    application.add_api_route("/test/backfill", run_backfill, methods=["POST"])
    application.add_api_route("/test/nearest", nearest)
    return application


def _client(app: FastAPI) -> TestClient:
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def app(migrated_database: None, test_settings: Settings, upload_dir: Path) -> FastAPI:
    return _make_app(test_settings, upload_dir)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with _client(app) as test:
        yield test


@pytest.fixture
def headers(client: TestClient) -> dict[str, str]:
    return _login_as_new_user(client)


def _login_as_new_user(client: TestClient) -> dict[str, str]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _user_id(client: TestClient, headers: dict[str, str]) -> str:
    return client.get("/api/v1/auth/me", headers=headers).json()["id"]


def _upload(client: TestClient, headers: dict[str, str], name: str, data: bytes) -> str:
    response = client.post(f"{API}/upload", headers=headers, files={"file": (name, data)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _version_id(client: TestClient, headers: dict[str, str], document_id: str) -> str:
    return client.get(f"{API}/{document_id}", headers=headers).json()["versions"][-1]["id"]


def _status(client: TestClient, headers: dict[str, str], document_id: str) -> dict[str, Any]:
    return client.get(f"{API}/{document_id}/status", headers=headers).json()


def test_every_chunk_gets_one_vector_of_length_one(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", (HOLIDAYS + EXPENSES).encode())

    stored = client.get(f"/test/vectors/{_version_id(client, headers, document_id)}").json()

    assert stored["chunks"] > 1
    assert len(stored["vectors"]) == stored["chunks"]
    for vector in stored["vectors"]:
        assert (vector["model"], vector["version"], vector["dimensions"]) == (
            "hashing-v1",
            "1",
            256,
        )
        assert vector["norm"] == pytest.approx(1.0)


def test_embedding_status_reports_the_model_and_the_counts(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", (HOLIDAYS + EXPENSES).encode())

    response = client.get(f"{API}/{document_id}/embeddings", headers=headers)

    assert response.status_code == 200
    body = response.json()
    model = {"model": "hashing-v1", "version": "1", "dimensions": 256}
    assert body["current_model"] == model
    assert body["chunk_count"] == body["embedded_count"] > 1
    assert body["complete"] is True
    assert body["embedding"] == model | {"chunks": body["chunk_count"], "truncated": 0}
    assert body["models"] == [
        {"name": "hashing-v1", "version": "1", "dimensions": 256, "count": body["chunk_count"]}
    ]


def test_embedding_status_follows_the_document_rules(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", HOLIDAYS.encode())
    other = _login_as_new_user(client)

    assert client.get(f"{API}/{document_id}/embeddings", headers=other).status_code == 404
    assert client.get(f"{API}/{document_id}/embeddings").status_code == 401
    assert client.get(f"{API}/{uuid.uuid4()}/embeddings", headers=headers).status_code == 404


def test_processing_again_replaces_the_vectors(client: TestClient, headers: dict[str, str]) -> None:
    document_id = _upload(client, headers, "guide.md", (HOLIDAYS + EXPENSES).encode())
    version_id = _version_id(client, headers, document_id)
    before = client.get(f"/test/vectors/{version_id}").json()

    assert client.post(f"{API}/{document_id}/process", headers=headers).status_code == 202

    after = client.get(f"/test/vectors/{version_id}").json()
    assert len(after["vectors"]) == after["chunks"] == before["chunks"]


def test_deleting_a_document_deletes_its_vectors(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", HOLIDAYS.encode())
    version_id = _version_id(client, headers, document_id)

    assert client.delete(f"{API}/{document_id}", headers=headers).status_code == 204

    assert client.get(f"/test/vectors/{version_id}").json() == {"chunks": 0, "vectors": []}


@pytest.mark.parametrize("model", [BrokenModel(), UnavailableModel()])
def test_document_fails_with_a_clear_reason_when_it_cannot_be_embedded(
    migrated_database: None,
    test_settings: Settings,
    upload_dir: Path,
    model: HashingEmbeddingModel,
) -> None:
    with _client(_make_app(test_settings, upload_dir, model)) as client:
        headers = _login_as_new_user(client)
        document_id = _upload(client, headers, "guide.md", HOLIDAYS.encode())

        status = _status(client, headers, document_id)
        stored = client.get(f"/test/vectors/{_version_id(client, headers, document_id)}").json()

    assert (status["status"], status["processing_error"]) == ("failed", EMBEDDING_FAILED)
    # Nothing half-done is kept: no chunks without vectors.
    assert stored == {"chunks": 0, "vectors": []}


def test_backfill_embeds_older_documents_after_a_model_change(
    migrated_database: None, test_settings: Settings, upload_dir: Path
) -> None:
    with _client(_make_app(test_settings, upload_dir)) as old:
        headers = _login_as_new_user(old)
        document_id = _upload(old, headers, "guide.md", (HOLIDAYS + EXPENSES).encode())

    newer = HashingEmbeddingModel(version="2")
    with _client(_make_app(test_settings, upload_dir, newer)) as client:
        before = client.get(f"{API}/{document_id}/embeddings", headers=headers).json()
        result = client.post("/test/backfill").json()
        after = client.get(f"{API}/{document_id}/embeddings", headers=headers).json()
        again = client.post("/test/backfill").json()
        pruned = client.post("/test/backfill", params={"prune": True}).json()
        final = client.get(f"{API}/{document_id}/embeddings", headers=headers).json()

    assert (before["complete"], before["embedded_count"]) == (False, 0)
    assert [m["version"] for m in before["models"]] == ["1"]
    assert result["versions"] >= 1 and result["chunks"] >= before["chunk_count"]
    assert after["complete"] is True
    assert after["embedding"]["backfilled"] is True
    assert [m["version"] for m in after["models"]] == ["1", "2"]
    assert (again["versions"], again["chunks"]) == (0, 0)  # nothing left to do
    assert pruned["pruned"] >= before["chunk_count"]
    assert [m["version"] for m in final["models"]] == ["2"]


def test_search_finds_the_closest_chunk_within_the_callers_documents(
    client: TestClient, headers: dict[str, str]
) -> None:
    holidays = _upload(client, headers, "holidays.md", HOLIDAYS.encode())
    expenses = _upload(client, headers, "expenses.txt", EXPENSES.encode())
    other_headers = _login_as_new_user(client)
    _upload(client, other_headers, "theirs.md", HOLIDAYS.encode())
    owner = _user_id(client, headers)

    def search(**params: str) -> list[dict[str, Any]]:
        return client.get("/test/nearest", params={"owner": owner} | params).json()

    best = search(q="receipt claim taxis flights economy")
    assert best[0]["document_id"] == expenses
    assert all(hit["document_id"] in (holidays, expenses) for hit in best)  # never theirs
    assert [hit["distance"] for hit in best] == sorted(hit["distance"] for hit in best)
    only = search(q="receipt claim taxis flights economy", document=holidays)
    assert {hit["document_id"] for hit in only} == {holidays}
    markdown = search(q="receipt claim", content_type="text/markdown")
    assert {hit["document_id"] for hit in markdown} == {holidays}


def test_search_uses_only_the_newest_version_of_ready_documents(
    app: FastAPI, client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "guide.md", HOLIDAYS.encode())
    owner = _user_id(client, headers)
    newer = client.post(
        f"{API}/{document_id}/versions",
        headers=headers,
        files={"file": ("guide.md", EXPENSES.encode())},
    )
    assert newer.status_code == 201, newer.text

    hits = client.get("/test/nearest", params={"owner": owner, "q": "holiday"}).json()
    assert hits and all("Holidays" not in hit["content"] for hit in hits)  # version 1 is old

    client.post(f"/test/set-status/{document_id}", params={"value": "processing"})
    assert client.get("/test/nearest", params={"owner": owner, "q": "receipt"}).json() == []


@pytest.mark.anyio
async def test_vector_index_exists_and_is_used_for_the_default_model(
    session: AsyncSession,
) -> None:
    indexdef = await session.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = :name"),
        {"name": "ix_embeddings_hnsw_baai_bge_small_en_v1_5"},
    )
    assert indexdef is not None
    assert "USING hnsw (((embedding)::vector(384)) vector_cosine_ops)" in indexdef
    assert "WHERE ((model_name)::text = 'BAAI/bge-small-en-v1.5'::text)" in indexdef

    spec = EmbeddingSpec("BAAI/bge-small-en-v1.5", "test-revision", 384)
    query_vector = [random.random() for _ in range(384)]  # noqa: S311
    # With few rows PostgreSQL rightly prefers sorting them. Forbidding the sort asks whether
    # the query can use the index at all (same expression and model condition as the index).
    await session.execute(text("SET LOCAL enable_seqscan = off"))
    await session.execute(text("SET LOCAL enable_sort = off"))
    connection = await session.connection()
    compiled = nearest_query(spec, query_vector, 5, uuid.uuid4()).compile(
        dialect=connection.dialect, compile_kwargs={"render_postcompile": True}
    )
    # Raw driver SQL skips SQLAlchemy's type conversion: send the vector as pgvector text.
    params = {
        key: str(value).replace(" ", "") if isinstance(value, list) else value
        for key, value in compiled.params.items()
    }
    plan = await connection.exec_driver_sql(f"EXPLAIN {compiled}", params)
    assert "ix_embeddings_hnsw_baai_bge_small_en_v1_5" in "\n".join(row[0] for row in plan)
