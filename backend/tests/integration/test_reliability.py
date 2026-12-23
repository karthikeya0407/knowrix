"""Phase 18 reliability: the database and Redis unreachable, the model timing out or hanging,
the same document processed twice at once, and a processing job failing halfway. (Worker
crashes and repeated messages: tests/integration/test_jobs.py.)"""

import asyncio
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.generation.providers import FakeLLMProvider, LLMUnavailableError
from app.main import create_app
from app.models import Chunk, DocumentVersion, ProcessingJob
from app.services import answering

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"
TEXT = b"# Holidays\n\nEveryone gets 25 days of paid holiday each year.\n"
CLOSED_PORT = 9  # nothing listens there


class HangingProvider(FakeLLMProvider):
    async def stream(self, request):
        await asyncio.sleep(3600)
        yield  # pragma: no cover


class TimingOutProvider(FakeLLMProvider):
    async def stream(self, request):
        raise LLMUnavailableError("APITimeoutError")
        yield  # pragma: no cover


class RecordingDispatcher:
    retries = True

    def __init__(self) -> None:
        self.sent = []

    async def submit(self, kind, record_id, *, background=None, countdown=0.0) -> bool:
        self.sent.append((kind, record_id))
        return True


def _client(settings: Settings, tmp_path: Path, **models) -> TestClient:
    application = create_app(settings, storage=LocalFileStorage(tmp_path / "uploads"), **models)
    return TestClient(
        application,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
        raise_server_exceptions=False,
    )


def _login(client: TestClient) -> dict[str, str]:
    email = f"rel-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict) -> str:
    response = client.post(
        f"{API}/documents/upload", headers=headers, files={"file": ("h.md", TEXT)}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_an_unreachable_database_gives_503_and_no_details(
    test_settings: Settings, tmp_path: Path
) -> None:
    settings = test_settings.model_copy(
        update={"database_port": CLOSED_PORT, "database_pool_timeout": 2}
    )
    with _client(settings, tmp_path) as client:
        started = time.perf_counter()
        ready = client.get(f"{API}/health/ready")
        login = client.post(
            f"{API}/auth/login", json={"email": "a@example.com", "password": PASSWORD}
        )
        elapsed = time.perf_counter() - started
    assert ready.status_code == 503 and ready.json()["checks"]["database"]["status"] == "error"
    assert login.status_code == 503
    assert login.json()["error"]["code"] == "service_unavailable"
    assert (
        "psycopg" not in login.text.lower()
        and str(CLOSED_PORT) not in login.json()["error"]["message"]
    )
    assert elapsed < 10


def test_an_unreachable_redis_slows_nothing_and_loses_no_job(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    settings = test_settings.model_copy(
        update={
            "task_backend": "celery",
            "cache_backend": "redis",
            "rate_limit_enabled": True,
            "redis_port": CLOSED_PORT,
            "redis_password": SecretStr(""),
        }
    )
    with _client(settings, tmp_path) as client:
        headers = _login(client)
        started = time.perf_counter()
        document_id = _upload(client, headers)
        upload_s = time.perf_counter() - started
        status = client.get(f"{API}/documents/{document_id}/status", headers=headers).json()
        searches = []
        for _ in range(3):
            began = time.perf_counter()
            response = client.post(
                f"{API}/search", headers=headers, json={"query": "holiday", "retriever": "sparse"}
            )
            searches.append(
                (response.status_code, response.json()["cached"], time.perf_counter() - began)
            )
        ready = client.get(f"{API}/health/ready").json()
    # The job is safe in the database and will be sent when Redis is back (the sweep).
    assert status["status"] == "uploaded" and status["jobs"][0]["status"] == "queued"
    assert upload_s < 8
    # Searches work without the cache or the rate limiter, and quickly after the first.
    assert all(code == 200 and not cached for code, cached, _ in searches)
    assert max(seconds for _, _, seconds in searches[1:]) < 1.0
    assert ready["checks"]["queue"]["status"] == "error"


@pytest.mark.parametrize("stream", [False, True])
def test_a_model_that_times_out_gives_503_or_an_error_event(
    migrated_database: None, test_settings: Settings, tmp_path: Path, stream: bool
) -> None:
    with _client(test_settings, tmp_path, llm_provider=TimingOutProvider()) as client:
        headers = _login(client)
        _upload(client, headers)
        response = client.post(
            f"{API}/chat",
            headers=headers,
            json={"question": "How many holiday days?", "stream": stream},
        )
    if stream:
        assert response.status_code == 200
        assert "event: error" in response.text and "service_unavailable" in response.text
    else:
        assert response.status_code == 503
        assert (
            response.json()["error"]["message"]
            == "Answers are not available right now. Try again later."
        )


@pytest.mark.parametrize("stream", [False, True])
def test_a_hanging_model_is_cut_off_at_the_deadline(
    migrated_database: None, test_settings: Settings, tmp_path: Path, monkeypatch, stream: bool
) -> None:
    settings = test_settings.model_copy(update={"llm_timeout_seconds": 0.3, "llm_max_retries": 0})
    monkeypatch.setattr(answering, "DEADLINE_MARGIN_SECONDS", 0.2)
    with _client(settings, tmp_path, llm_provider=HangingProvider()) as client:
        headers = _login(client)
        _upload(client, headers)
        started = time.perf_counter()
        response = client.post(
            f"{API}/chat",
            headers=headers,
            json={"question": "How many holiday days?", "stream": stream},
        )
        elapsed = time.perf_counter() - started
    assert elapsed < 5
    if stream:
        assert "event: error" in response.text
    else:
        assert response.status_code == 503


def test_processing_the_same_document_twice_at_once_starts_one_job(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    dispatcher = RecordingDispatcher()
    with _client(test_settings, tmp_path, dispatcher=dispatcher) as client:
        headers = _login(client)
        document_id = _upload(client, headers)
        # The upload's job is still queued (nothing runs it here). Fail it, so that both
        # requests below may start a new one, then send them at the same moment.

        async def fail_job() -> None:
            from sqlalchemy import update

            from app.models import JobStatus

            async with client.app.state.database.session_factory() as session:
                await session.execute(
                    update(ProcessingJob)
                    .values(status=JobStatus.FAILED)
                    .where(
                        ProcessingJob.status == JobStatus.QUEUED,
                        ProcessingJob.document_version_id.in_(
                            select(DocumentVersion.id).where(
                                DocumentVersion.document_id == uuid.UUID(document_id)
                            )
                        ),
                    )
                )
                await session.commit()

        client.portal.call(fail_job)
        with ThreadPoolExecutor(4) as pool:
            responses = list(
                pool.map(
                    lambda _: client.post(
                        f"{API}/documents/{document_id}/process", headers=headers
                    ),
                    range(4),
                )
            )
        statuses = sorted(r.status_code for r in responses)

        async def queued() -> int:
            from app.models import JobStatus

            async with client.app.state.database.session_factory() as session:
                return await session.scalar(
                    select(func.count())
                    .select_from(ProcessingJob)
                    .join(DocumentVersion)
                    .where(
                        DocumentVersion.document_id == uuid.UUID(document_id),
                        ProcessingJob.status == JobStatus.QUEUED,
                    )
                )

        assert statuses == [202, 409, 409, 409]
        assert client.portal.call(queued) == 1


def test_a_crash_while_saving_leaves_nothing_half_done(
    migrated_database: None, test_settings: Settings, tmp_path: Path, monkeypatch
) -> None:
    from app.services import ingestion

    def broken_chunks(version_id, chunks):
        raise RuntimeError("database write failed halfway")

    monkeypatch.setattr(ingestion, "_chunks", broken_chunks)
    with _client(test_settings, tmp_path) as client:
        headers = _login(client)
        document_id = _upload(client, headers)
        status = client.get(f"{API}/documents/{document_id}/status", headers=headers).json()
        version_id = client.get(f"{API}/documents/{document_id}", headers=headers).json()[
            "versions"
        ][0]["id"]

        async def chunk_count() -> int:
            async with client.app.state.database.session_factory() as session:
                return await session.scalar(
                    select(func.count(Chunk.id)).where(
                        Chunk.document_version_id == uuid.UUID(version_id)
                    )
                )

        chunks = client.portal.call(chunk_count)
    # The crash is recorded on the job (inline backend: no retry), the document says why, and
    # no chunk without vectors is left behind.
    assert status["status"] == "failed"
    assert status["jobs"][0]["error_code"] == "unexpected"
    assert chunks == 0


def test_a_document_that_takes_too_long_is_stopped_at_the_time_limit(
    migrated_database: None, test_settings: Settings, tmp_path: Path, monkeypatch
) -> None:
    """Phase 20 (KI-032): a file whose parsing never ends does not keep its job running."""
    from app.services import ingestion

    slow_read = ingestion._read_and_chunk

    def endless_read(*args, **kwargs):
        time.sleep(3)  # stands in for a pathological PDF
        return slow_read(*args, **kwargs)

    monkeypatch.setattr(ingestion, "_read_and_chunk", endless_read)
    settings = test_settings.model_copy(update={"job_time_limit_seconds": 1.0})
    with _client(settings, tmp_path) as client:
        headers = _login(client)
        started = time.monotonic()
        document_id = _upload(client, headers)
        status = client.get(f"{API}/documents/{document_id}/status", headers=headers).json()
        elapsed = time.monotonic() - started
    assert status["status"] == "failed"
    assert status["jobs"][0]["error_code"] == "time_limit"
    assert "took too long" in status["jobs"][0]["error_message"]
    assert elapsed < 3
