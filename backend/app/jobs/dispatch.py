"""Sending a job to be run: to the Redis queue for a Celery worker, or inline in this process.

The database is the source of truth: a job row exists (status `queued`) before it is sent,
and the message only says "run job X". A message that is lost (Redis down, a crash between
commit and send) is sent again by the worker's sweep, and running a job twice is harmless:
a worker claims a job under a row lock and skips one that is running or finished.
"""

import logging
import uuid
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

from fastapi import BackgroundTasks
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import EvaluationRun, ProcessingJob

if TYPE_CHECKING:
    from app.jobs.runners import JobRunners

logger = logging.getLogger(__name__)


class JobKind(StrEnum):
    INGESTION = "ingestion"
    EMBEDDING = "embedding"
    EVALUATION = "evaluation"


# One queue per kind, so a long evaluation run never holds up documents being processed.
QUEUES = tuple(kind.value for kind in JobKind)


def task_name(kind: JobKind) -> str:
    return f"knowrix.{kind.value}"


class JobDispatcher(Protocol):
    # Whether failed jobs can be tried again later (needs a queue that can wait).
    retries: bool

    async def submit(
        self,
        kind: JobKind,
        record_id: uuid.UUID,
        *,
        background: BackgroundTasks | None = None,
        countdown: float = 0.0,
    ) -> bool:
        """Have the job run. True if it was sent (or started); False if it could not be sent
        now, in which case it stays queued and is sent again later."""
        ...


class InlineDispatcher:
    """Runs jobs inside this process: after the response (`background`), or right away when
    called from another job. No retries: a temporary failure fails the job (tests, trials)."""

    retries = False

    def __init__(self) -> None:
        self.runners: JobRunners | None = None

    async def submit(
        self,
        kind: JobKind,
        record_id: uuid.UUID,
        *,
        background: BackgroundTasks | None = None,
        countdown: float = 0.0,
    ) -> bool:
        if self.runners is None:
            raise RuntimeError("the inline dispatcher has no runners")
        if background is not None:
            background.add_task(self.runners.run, kind, record_id)
        else:
            await self.runners.run(kind, record_id)
        return True


class CeleryDispatcher:
    """Sends `knowrix.<kind>` tasks to Redis. Sending never blocks a request for long: a few
    quick tries, then the job is left queued for the sweep."""

    retries = True

    def __init__(self, celery: Any, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.celery = celery
        self.session_factory = session_factory

    async def submit(
        self,
        kind: JobKind,
        record_id: uuid.UUID,
        *,
        background: BackgroundTasks | None = None,
        countdown: float = 0.0,
    ) -> bool:
        try:
            await run_in_threadpool(self._send, kind, record_id, countdown)
        except Exception as exc:
            logger.warning(
                "could not send a job to the queue; it stays queued and will be sent again",
                extra={
                    "kind": kind.value,
                    "record_id": str(record_id),
                    "error_type": type(exc).__name__,
                },
            )
            return False
        model = EvaluationRun if kind == JobKind.EVALUATION else ProcessingJob
        async with self.session_factory() as session:
            await session.execute(
                update(model).where(model.id == record_id).values(dispatched_at=func.now())
            )
            await session.commit()
        return True

    def _send(self, kind: JobKind, record_id: uuid.UUID, countdown: float) -> None:
        self.celery.send_task(
            task_name(kind),
            args=[str(record_id)],
            queue=kind.value,
            countdown=countdown or None,
            retry=True,
            retry_policy={"max_retries": 1, "interval_start": 0, "interval_step": 0.2},
        )
