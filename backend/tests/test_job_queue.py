"""Background jobs without a database or Redis: retry waits, leases, the Redis address, the
Celery settings, dispatching and heartbeats (Phase 15, TD-086)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import BackgroundTasks
from pydantic import ValidationError

from app.core.config import Settings
from app.jobs.celery_app import create_celery
from app.jobs.dispatch import QUEUES, CeleryDispatcher, InlineDispatcher, JobKind, task_name
from app.jobs.lifecycle import heartbeat, is_abandoned, retry_delay, started_too_early
from app.models import ProcessingJob


def test_each_new_try_waits_four_times_longer() -> None:
    settings = Settings(_env_file=None, job_retry_base_seconds=30)
    assert [retry_delay(settings, n) for n in (1, 2, 3)] == [30, 120, 480]


def test_a_running_job_is_abandoned_once_its_heartbeat_is_older_than_the_lease() -> None:
    settings = Settings(_env_file=None, job_lease_seconds=120, job_heartbeat_seconds=15)
    now = datetime.now(UTC)
    assert not is_abandoned(now - timedelta(seconds=60), now - timedelta(hours=1), settings)
    assert is_abandoned(now - timedelta(seconds=180), None, settings)
    assert not is_abandoned(None, now, settings)  # just started, no beat yet
    assert is_abandoned(None, None, settings)
    assert started_too_early(now + timedelta(minutes=1))
    assert not started_too_early(now + timedelta(seconds=2))  # clock tolerance
    assert not started_too_early(None)


def test_job_settings_are_checked() -> None:
    with pytest.raises(ValidationError, match="twice"):
        Settings(_env_file=None, job_lease_seconds=20, job_heartbeat_seconds=15)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, task_backend="threads")


def test_the_redis_address_escapes_the_password() -> None:
    settings = Settings(_env_file=None, redis_password="p@ss/word:1", redis_db=2)
    assert settings.redis_url() == "redis://:p%40ss%2Fword%3A1@127.0.0.1:6379/2"
    assert Settings(_env_file=None).redis_url() == "redis://127.0.0.1:6379/0"


def test_celery_keeps_a_job_until_it_ran_and_takes_one_at_a_time() -> None:
    celery = create_celery(Settings(_env_file=None, redis_password="secret"))
    conf = celery.conf
    assert conf.task_acks_late and conf.task_reject_on_worker_lost
    assert conf.worker_prefetch_multiplier == 1 and conf.task_ignore_result
    assert conf.broker_url == "redis://:secret@127.0.0.1:6379/0"
    assert conf.broker_transport_options["visibility_timeout"] >= 3600
    assert QUEUES == ("ingestion", "embedding", "evaluation")
    assert task_name(JobKind.EMBEDDING) == "knowrix.embedding"


class StubCelery:
    def __init__(self, error: Exception | None = None) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.error = error

    def send_task(self, name: str, **options) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append((name, options))


class CountingSessions:
    """Stands in for a session factory; counts the statements a dispatcher runs."""

    def __init__(self) -> None:
        self.statements = 0

    def __call__(self):
        outer = self

        class Session:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def execute(self, statement):
                outer.statements += 1

            async def commit(self):
                pass

        return Session()


@pytest.mark.anyio
async def test_the_celery_dispatcher_sends_to_the_kinds_queue_and_records_it() -> None:
    celery, sessions = StubCelery(), CountingSessions()
    dispatcher = CeleryDispatcher(celery, sessions)
    record = uuid.uuid4()

    assert await dispatcher.submit(JobKind.EMBEDDING, record, countdown=30)
    assert await dispatcher.submit(JobKind.EVALUATION, record)

    (name, options), (_, second) = celery.sent
    assert name == "knowrix.embedding" and options["args"] == [str(record)]
    assert (options["queue"], options["countdown"]) == ("embedding", 30)
    assert second["countdown"] is None and second["queue"] == "evaluation"
    assert options["retry_policy"]["max_retries"] == 1
    assert sessions.statements == 2  # dispatched_at written after each send


@pytest.mark.anyio
async def test_a_job_that_cannot_be_sent_stays_queued_for_the_sweep() -> None:
    sessions = CountingSessions()
    dispatcher = CeleryDispatcher(StubCelery(ConnectionError("redis down")), sessions)
    assert not await dispatcher.submit(JobKind.INGESTION, uuid.uuid4())
    assert sessions.statements == 0
    assert dispatcher.retries and not InlineDispatcher.retries


@pytest.mark.anyio
async def test_the_inline_dispatcher_runs_after_the_response_or_at_once() -> None:
    dispatcher = InlineDispatcher()
    with pytest.raises(RuntimeError, match="no runners"):
        await dispatcher.submit(JobKind.INGESTION, uuid.uuid4())

    ran = []

    class Runners:
        async def run(self, kind, record_id):
            ran.append((kind, record_id))

    dispatcher.runners = Runners()
    record = uuid.uuid4()
    background = BackgroundTasks()
    await dispatcher.submit(JobKind.INGESTION, record, background=background)
    assert ran == [] and len(background.tasks) == 1
    await background()
    await dispatcher.submit(JobKind.EMBEDDING, record)
    assert ran == [(JobKind.INGESTION, record), (JobKind.EMBEDDING, record)]


@pytest.mark.anyio
async def test_a_heartbeat_is_written_while_the_work_runs_and_stops_after() -> None:
    sessions = CountingSessions()
    async with heartbeat(sessions, ProcessingJob, uuid.uuid4(), seconds=0.01):
        await asyncio.sleep(0.08)
    beats = sessions.statements
    assert beats >= 3
    await asyncio.sleep(0.05)
    assert sessions.statements == beats


@pytest.mark.anyio
async def test_a_failing_heartbeat_does_not_stop_the_work() -> None:
    def broken():
        raise ConnectionError("database down")

    async with heartbeat(broken, ProcessingJob, uuid.uuid4(), seconds=0.01):
        await asyncio.sleep(0.03)
