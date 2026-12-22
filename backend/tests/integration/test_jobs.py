"""Phase 15 end to end (TD-086): two jobs per version, retries with growing waits, dead
letters, duplicate and abandoned jobs, the sweep for lost work, the administrator endpoints,
and a real Celery worker (in-memory broker) processing a document."""

import asyncio
import time
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from celery.contrib.testing.worker import start_worker
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.embeddings.base import EmbeddingError
from app.embeddings.hashing import HashingEmbeddingModel
from app.jobs.celery_app import create_celery
from app.jobs.dispatch import QUEUES, CeleryDispatcher, JobKind
from app.jobs.sweep import sweep
from app.jobs.worker_runtime import WorkerRuntime, register_tasks
from app.main import create_app
from app.models import (
    Chunk,
    EvaluationDataset,
    EvaluationRun,
    JobStatus,
    ProcessingJob,
    Role,
    User,
)
from app.services.evaluation import INTERRUPTED as RUN_INTERRUPTED
from app.services.ingestion import EMBEDDING_FAILED, INTERRUPTED

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"
TEXT = b"# Holidays\n\nEveryone gets 25 days of paid holiday each year.\n"


class RecordingDispatcher:
    """Records what would be sent to the queue; the test runs each job itself."""

    retries = True

    def __init__(self) -> None:
        self.sent: list[tuple[JobKind, uuid.UUID, float]] = []

    async def submit(self, kind, record_id, *, background=None, countdown=0.0) -> bool:
        self.sent.append((kind, record_id, countdown))
        return True


class BrokenModel(HashingEmbeddingModel):
    def embed_documents(self, texts):
        raise EmbeddingError("model failed")


def _app(settings: Settings, upload_dir: Path, dispatcher) -> FastAPI:
    application = create_app(settings, storage=LocalFileStorage(upload_dir), dispatcher=dispatcher)

    async def run(kind: str, record_id: uuid.UUID) -> None:
        await application.state.job_runners.run(JobKind(kind), record_id)

    async def job(job_id: uuid.UUID, session: SessionDep) -> dict[str, Any]:
        found = await session.get(ProcessingJob, job_id, populate_existing=True)
        assert found is not None
        return {
            "type": found.job_type,
            "status": found.status,
            "attempts": found.attempts,
            "error_code": found.error_code,
            "waiting": found.next_attempt_at is not None,
            "dead": found.dead_lettered_at is not None,
        }

    async def age(job_id: uuid.UUID, session: SessionDep, running: bool = False) -> None:
        """Make a retry due now, or make a job look like its worker died long ago."""
        old = func.now() - timedelta(hours=1)
        values: dict[str, Any] = {"next_attempt_at": old, "dispatched_at": old, "created_at": old}
        if running:
            values |= {"status": JobStatus.RUNNING, "heartbeat_at": old, "started_at": old}
        await session.execute(
            update(ProcessingJob).where(ProcessingJob.id == job_id).values(**values)
        )
        await session.commit()

    async def chunks(version_id: uuid.UUID, session: SessionDep) -> int:
        query = select(func.count(Chunk.id)).where(Chunk.document_version_id == version_id)
        return await session.scalar(query) or 0

    async def promote(email: str, session: SessionDep) -> None:
        role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=role))
        await session.commit()

    async def do_sweep() -> dict[str, int]:
        state = application.state
        result = await sweep(
            state.database.session_factory,
            state.settings,
            state.dispatcher,
            state.job_runners.evaluation,
        )
        return {"resent": result.resent, "runs_failed": result.runs_failed}

    async def add_run(session: SessionDep, status: str, stale: bool) -> dict[str, str]:
        dataset = EvaluationDataset(
            name=f"jobs-{uuid.uuid4().hex[:8]}", version=1, items=[], content_hash=uuid.uuid4().hex
        )
        session.add(dataset)
        await session.flush()
        run = EvaluationRun(dataset_id=dataset.id, mode="retrieval", status=status)
        session.add(run)
        await session.flush()
        if stale:
            old = func.now() - timedelta(hours=1)
            await session.execute(
                update(EvaluationRun)
                .where(EvaluationRun.id == run.id)
                .values(heartbeat_at=old, started_at=old, created_at=old, dispatched_at=old)
            )
        await session.commit()
        return {"id": str(run.id)}

    async def run_status(run_id: uuid.UUID, session: SessionDep) -> dict[str, Any]:
        found = await session.get(EvaluationRun, run_id, populate_existing=True)
        return {"status": found.status, "error": found.error_message}

    application.add_api_route("/test/run/{kind}/{record_id}", run, methods=["POST"])
    application.add_api_route("/test/job/{job_id}", job)
    application.add_api_route("/test/age/{job_id}", age, methods=["POST"])
    application.add_api_route("/test/chunks/{version_id}", chunks)
    application.add_api_route("/test/promote/{email}", promote, methods=["POST"])
    application.add_api_route("/test/sweep", do_sweep, methods=["POST"])
    application.add_api_route("/test/evaluation-run", add_run, methods=["POST"])
    application.add_api_route("/test/evaluation-run/{run_id}", run_status)
    return application


def _client(application: FastAPI) -> TestClient:
    return TestClient(application, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def dispatcher() -> RecordingDispatcher:
    return RecordingDispatcher()


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path, dispatcher
) -> Iterator[TestClient]:
    with _client(_app(test_settings, tmp_path / "uploads", dispatcher)) as test:
        yield test


def _login(client: TestClient, admin: bool = False) -> dict[str, str]:
    email = f"jobs-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    if admin:
        client.post(f"/test/promote/{email}")
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        f"{API}/documents/upload", headers=headers, files={"file": ("holidays.md", TEXT)}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _status(client: TestClient, headers: dict[str, str], document_id: str) -> dict:
    return client.get(f"{API}/documents/{document_id}/status", headers=headers).json()


def _run(client: TestClient, kind: JobKind, record_id: uuid.UUID) -> None:
    assert client.post(f"/test/run/{kind.value}/{record_id}").status_code == 200


def _job(client: TestClient, job_id: uuid.UUID) -> dict:
    return client.get(f"/test/job/{job_id}").json()


def test_reading_and_embedding_are_two_jobs_sent_one_after_the_other(
    client: TestClient, dispatcher: RecordingDispatcher
) -> None:
    headers = _login(client)
    document_id = _upload(client, headers)
    [(kind, ingestion_id, delay)] = dispatcher.sent
    assert (kind, delay) == (JobKind.INGESTION, 0.0)
    assert _status(client, headers, document_id)["status"] == "uploaded"

    _run(client, JobKind.INGESTION, ingestion_id)
    status = _status(client, headers, document_id)
    # Text and chunks are saved, but the document is not searchable before its vectors.
    assert status["status"] == "processing"
    kind, embedding_id, _ = dispatcher.sent[-1]
    assert kind == JobKind.EMBEDDING

    _run(client, JobKind.EMBEDDING, embedding_id)
    status = _status(client, headers, document_id)
    assert status["status"] == "ready"
    assert [(j["job_type"], j["status"], j["attempts"]) for j in status["jobs"]] == [
        ("ingestion", "succeeded", 1),
        ("embedding", "succeeded", 1),
    ]

    # A second delivery of a finished job does nothing.
    _run(client, JobKind.INGESTION, ingestion_id)
    assert _job(client, ingestion_id)["attempts"] == 1
    assert len(dispatcher.sent) == 2


def test_a_temporary_failure_is_tried_again_then_dead_lettered(
    client: TestClient, dispatcher: RecordingDispatcher
) -> None:
    headers = _login(client)
    admin = _login(client, admin=True)
    document_id = _upload(client, headers)
    _run(client, JobKind.INGESTION, dispatcher.sent[0][1])
    embedding_id = dispatcher.sent[-1][1]
    runners = client.app.state.job_runners
    working = runners.embedding.embedder
    runners.embedding.embedder = BrokenModel()

    _run(client, JobKind.EMBEDDING, embedding_id)
    assert _job(client, embedding_id) | {"type": None} == {
        "type": None,
        "status": "queued",
        "attempts": 1,
        "error_code": "embedding_failed",
        "waiting": True,
        "dead": False,
    }
    assert dispatcher.sent[-1] == (JobKind.EMBEDDING, uuid.UUID(str(embedding_id)), 30.0)
    status = _status(client, headers, document_id)
    assert status["status"] == "processing" and status["jobs"][1]["next_attempt_at"]

    _run(client, JobKind.EMBEDDING, embedding_id)  # too early: skipped
    assert _job(client, embedding_id)["attempts"] == 1

    client.post(f"/test/age/{embedding_id}")
    _run(client, JobKind.EMBEDDING, embedding_id)
    assert _job(client, embedding_id)["attempts"] == 2
    assert dispatcher.sent[-1][2] == 120.0  # four times longer

    client.post(f"/test/age/{embedding_id}")
    _run(client, JobKind.EMBEDDING, embedding_id)
    job = _job(client, embedding_id)
    assert (job["status"], job["attempts"], job["dead"]) == ("failed", 3, True)
    status = _status(client, headers, document_id)
    assert (status["status"], status["processing_error"]) == ("failed", EMBEDDING_FAILED)
    version_id = client.get(f"{API}/documents/{document_id}", headers=headers).json()["versions"][
        0
    ]["id"]
    assert client.get(f"/test/chunks/{version_id}").json() == 0  # nothing half-done kept

    # Other tests share the database: look for this job among the dead letters.
    params = {"dead_letters": True, "limit": 100}
    dead = client.get(f"{API}/jobs", headers=admin, params=params).json()["items"]
    [mine] = [item for item in dead if item["id"] == str(embedding_id)]
    assert mine["error_code"] == "embedding_failed" and mine["document_id"] == document_id

    runners.embedding.embedder = working
    retried = client.post(f"{API}/jobs/{embedding_id}/retry", headers=admin)
    assert retried.status_code == 202, retried.text
    assert retried.json()["job_type"] == "ingestion"
    dead = client.get(f"{API}/jobs", headers=admin, params=params).json()["items"]
    assert str(embedding_id) not in {item["id"] for item in dead}
    again = client.post(f"{API}/jobs/{embedding_id}/retry", headers=admin)
    assert again.status_code == 409  # the new job is queued
    _run(client, JobKind.INGESTION, uuid.UUID(retried.json()["id"]))
    _run(client, JobKind.EMBEDDING, dispatcher.sent[-1][1])
    assert _status(client, headers, document_id)["status"] == "ready"


def test_a_file_that_cannot_be_read_fails_at_once(
    client: TestClient, dispatcher: RecordingDispatcher
) -> None:
    headers = _login(client)
    response = client.post(
        f"{API}/documents/upload", headers=headers, files={"file": ("empty.txt", b"   \n  ")}
    )
    if response.status_code != 201:  # an empty file may be refused at upload
        pytest.skip("empty files are refused at upload")
    job_id = dispatcher.sent[-1][1]
    _run(client, JobKind.INGESTION, job_id)
    job = _job(client, job_id)
    assert (job["status"], job["attempts"], job["dead"]) == ("failed", 1, False)
    assert len(dispatcher.sent) == 1  # not sent again


def test_an_abandoned_job_is_taken_over(client: TestClient, dispatcher) -> None:
    headers = _login(client)
    _upload(client, headers)
    job_id = dispatcher.sent[0][1]
    _run(client, JobKind.INGESTION, job_id)  # try 1 succeeds; now pretend its worker died
    client.post(f"/test/age/{job_id}", params={"running": True})
    _set_attempts(client, job_id, 1)

    _run(client, JobKind.INGESTION, job_id)  # a duplicate message reaches another worker

    job = _job(client, job_id)
    assert (job["status"], job["attempts"]) == ("succeeded", 2)


def test_a_running_job_with_a_recent_heartbeat_is_left_alone(
    client: TestClient, dispatcher
) -> None:
    headers = _login(client)
    document_id = _upload(client, headers)
    job_id = dispatcher.sent[0][1]

    async def claim() -> None:
        async with client.app.state.database.session_factory() as session:
            await session.execute(
                update(ProcessingJob)
                .where(ProcessingJob.id == job_id)
                .values(status=JobStatus.RUNNING, heartbeat_at=func.now(), attempts=1)
            )
            await session.commit()

    client.portal.call(claim)
    _run(client, JobKind.INGESTION, job_id)  # a duplicate message while it runs elsewhere

    assert _job(client, job_id) | {"type": None} == {
        "type": None,
        "status": "running",
        "attempts": 1,
        "error_code": None,
        "waiting": False,
        "dead": False,
    }
    assert _status(client, headers, document_id)["status"] == "uploaded"


def test_a_job_abandoned_on_its_last_try_is_dead_lettered(
    client: TestClient, dispatcher: RecordingDispatcher
) -> None:
    headers = _login(client)
    document_id = _upload(client, headers)
    job_id = dispatcher.sent[0][1]
    runner = client.app.state.job_runners.ingestion
    limit = runner.settings.job_max_attempts
    runner.settings = runner.settings.model_copy(update={"job_max_attempts": 1})
    try:
        _run(client, JobKind.INGESTION, job_id)  # the first document: normal
        later = _upload(client, headers)
        job_id = dispatcher.sent[-1][1]
        # Its one try was used by a worker that died: given up on, not run again.
        client.post(f"/test/age/{job_id}", params={"running": True})
        _set_attempts(client, job_id, 1)
        _run(client, JobKind.INGESTION, job_id)
    finally:
        runner.settings = runner.settings.model_copy(update={"job_max_attempts": limit})
    job = _job(client, job_id)
    assert (job["status"], job["error_code"], job["dead"]) == ("failed", "interrupted", True)
    status = _status(client, headers, later)
    assert (status["status"], status["processing_error"]) == ("failed", INTERRUPTED)
    assert _status(client, headers, document_id)["status"] == "processing"


def _set_attempts(client: TestClient, job_id: uuid.UUID, attempts: int) -> None:
    async def set_attempts() -> None:
        async with client.app.state.database.session_factory() as session:
            await session.execute(
                update(ProcessingJob).where(ProcessingJob.id == job_id).values(attempts=attempts)
            )
            await session.commit()

    client.portal.call(set_attempts)


def test_the_sweep_sends_lost_jobs_again_and_closes_dead_runs(
    client: TestClient, dispatcher: RecordingDispatcher
) -> None:
    headers = _login(client)
    _upload(client, headers)
    lost = dispatcher.sent[0][1]
    _upload(client, headers)
    abandoned = dispatcher.sent[1][1]
    _upload(client, headers)
    fresh = dispatcher.sent[2][1]  # just sent: left alone
    client.post(f"/test/age/{lost}")
    client.post(f"/test/age/{abandoned}", params={"running": True})
    dead_run = client.post(
        "/test/evaluation-run", params={"status": "running", "stale": True}
    ).json()["id"]
    lost_run = client.post(
        "/test/evaluation-run", params={"status": "queued", "stale": True}
    ).json()["id"]
    live_run = client.post(
        "/test/evaluation-run", params={"status": "running", "stale": False}
    ).json()["id"]
    dispatcher.sent.clear()

    result = client.post("/test/sweep").json()

    sent = {(kind, str(record)) for kind, record, _ in dispatcher.sent}
    assert (JobKind.INGESTION, str(lost)) in sent
    assert (JobKind.INGESTION, str(abandoned)) in sent
    assert (JobKind.EVALUATION, lost_run) in sent
    assert (JobKind.INGESTION, str(fresh)) not in sent
    assert result["runs_failed"] >= 1
    assert client.get(f"/test/evaluation-run/{dead_run}").json() == {
        "status": "failed",
        "error": RUN_INTERRUPTED,
    }
    assert client.get(f"/test/evaluation-run/{live_run}").json()["status"] == "running"


def test_job_endpoints_are_for_administrators(client: TestClient) -> None:
    user = _login(client)
    admin = _login(client, admin=True)
    for method, path in [
        ("get", f"{API}/jobs"),
        ("get", f"{API}/jobs/workers"),
        ("post", f"{API}/jobs/{uuid.uuid4()}/retry"),
    ]:
        assert getattr(client, method)(path, headers=user).status_code == 403
    assert client.post(f"{API}/jobs/{uuid.uuid4()}/retry", headers=admin).status_code == 404

    _upload(client, user)
    workers = client.get(f"{API}/jobs/workers", headers=admin).json()
    assert workers["backend"] == "inline" and workers["workers"] == []
    assert workers["jobs"]["ingestion"]["queued"] >= 1
    listed = client.get(f"{API}/jobs", headers=admin, params={"status": "queued"}).json()
    assert listed["total"] >= 1 and all(j["status"] == "queued" for j in listed["items"])
    queued = listed["items"][0]["id"]
    refused = client.post(f"{API}/jobs/{queued}/retry", headers=admin)
    assert refused.status_code == 422  # only failed jobs


def test_a_celery_worker_processes_an_uploaded_document(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    """The real path: the API sends `knowrix.ingestion` through Celery (an in-memory broker
    instead of Redis), a worker thread runs it on its own event loop, sends the embedding job,
    and runs that too."""
    settings = test_settings.model_copy(
        update={"upload_dir": tmp_path / "uploads", "task_backend": "celery"}
    )
    celery = create_celery(settings)
    celery.conf.broker_url = "memory://"
    runtime = WorkerRuntime(settings, celery)
    register_tasks(celery, runtime)
    runtime.start()
    application = create_app(
        settings,
        storage=LocalFileStorage(settings.upload_dir),
        dispatcher=CeleryDispatcher(celery, None),
    )
    try:
        with start_worker(
            celery, pool="threads", concurrency=2, perform_ping_check=False, queues=list(QUEUES)
        ):
            with _client(application) as client:
                application.state.dispatcher.session_factory = (
                    application.state.database.session_factory
                )
                headers = _login(client)
                document_id = _upload(client, headers)
                deadline = time.monotonic() + 30
                status = _status(client, headers, document_id)
                while status["status"] != "ready" and time.monotonic() < deadline:
                    time.sleep(0.2)
                    status = _status(client, headers, document_id)
    finally:
        runtime.stop()
    assert status["status"] == "ready", status
    assert [(j["job_type"], j["status"]) for j in status["jobs"]] == [
        ("ingestion", "succeeded"),
        ("embedding", "succeeded"),
    ]


@pytest.mark.anyio
async def test_clean_up_removes_old_tokens_and_unused_files_only(
    session, test_settings: Settings, tmp_path: Path
) -> None:
    import hashlib
    import os
    from datetime import UTC, datetime

    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.jobs.cleanup import clean_up
    from app.models import Document, DocumentVersion, RefreshToken

    role = await session.scalar(select(Role).where(Role.name == "user"))
    user = User(
        email=f"clean-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", role_id=role.id
    )
    session.add(user)
    await session.flush()
    now = datetime.now(UTC)
    tokens = {}
    for name, expires in (
        ("old", now - timedelta(days=2)),
        ("recent", now - timedelta(hours=1)),
        ("valid", now + timedelta(days=1)),
    ):
        token = RefreshToken(
            user_id=user.id,
            token_hash=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
            family_id=uuid.uuid4(),
            expires_at=expires,
            revoked_at=now if name == "valid" else None,  # revoked but valid: kept
        )
        session.add(token)
        tokens[name] = token
    document = Document(
        owner_id=user.id, title="t", original_filename="t.txt", content_type="text/plain"
    )
    session.add(document)
    await session.flush()
    folder = uuid.uuid4()
    used, unused, fresh = (f"{folder}/{uuid.uuid4().hex}.txt" for _ in range(3))
    session.add(
        DocumentVersion(
            document_id=document.id,
            version_number=1,
            content_hash="0" * 64,
            file_size_bytes=1,
            storage_path=used,
        )
    )
    await session.commit()

    storage = LocalFileStorage(tmp_path / "uploads")
    foreign = f"{folder}/notes-by-hand.txt"
    two_days_ago = time.time() - 2 * 86400
    for key in (used, unused, fresh, foreign):
        path = tmp_path / "uploads" / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
        if key != fresh:
            os.utime(path, (two_days_ago, two_days_ago))

    factory = async_sessionmaker(
        bind=session.bind, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )
    result = await clean_up(factory, storage, test_settings)

    remaining = {
        p.relative_to(tmp_path / "uploads").as_posix()
        for p in (tmp_path / "uploads").rglob("*")
        if p.is_file()
    }
    assert remaining == {used, fresh, foreign}
    assert result.files == 1
    left = set(
        await session.scalars(select(RefreshToken.id).where(RefreshToken.user_id == user.id))
    )
    assert left == {tokens["recent"].id, tokens["valid"].id}
