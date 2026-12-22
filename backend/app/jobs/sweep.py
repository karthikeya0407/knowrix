"""Finding work that was lost (TD-086), run by every worker at startup and then regularly:

- a **running** job or evaluation run whose heartbeat stopped: its worker died. A document job
  is sent again (the next worker takes it over, or fails it after its last try); an evaluation
  run is marked failed, keeping the questions already measured.
- a **queued** job or run that was sent long ago (or never) and has not started: the message
  was lost (Redis restarted, a crash between commit and send). It is sent again.

Sending something twice is harmless: a job is claimed under a lock (`app.services.ingestion`).
"""

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.jobs.dispatch import JobDispatcher, JobKind
from app.jobs.lifecycle import now
from app.models import EvaluationRun, EvaluationRunStatus, JobStatus, ProcessingJob
from app.services.evaluation import INTERRUPTED, EvaluationRunner

logger = logging.getLogger(__name__)


@dataclass
class SweepResult:
    resent: int = 0
    runs_failed: int = 0


async def sweep(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    dispatcher: JobDispatcher,
    evaluation: EvaluationRunner,
) -> SweepResult:
    result = SweepResult()
    moment = now()
    lease = moment - timedelta(seconds=settings.job_lease_seconds)
    resend = moment - timedelta(seconds=settings.job_resend_after_seconds)
    async with session_factory() as session:
        jobs = list(
            await session.scalars(
                select(ProcessingJob).where(
                    or_(
                        (ProcessingJob.status == JobStatus.RUNNING)
                        & (
                            ProcessingJob.heartbeat_at.is_(None)
                            | (ProcessingJob.heartbeat_at < lease)
                        ),
                        (ProcessingJob.status == JobStatus.QUEUED)
                        & (
                            ProcessingJob.dispatched_at.is_(None)
                            | (ProcessingJob.dispatched_at < resend)
                        )
                        & (
                            ProcessingJob.next_attempt_at.is_(None)
                            | (ProcessingJob.next_attempt_at <= moment)
                        )
                        & (ProcessingJob.created_at < resend),
                    )
                )
            )
        )
        runs = list(
            await session.scalars(
                select(EvaluationRun).where(
                    or_(
                        (EvaluationRun.status == EvaluationRunStatus.RUNNING)
                        & (
                            EvaluationRun.heartbeat_at.is_(None)
                            | (EvaluationRun.heartbeat_at < lease)
                        ),
                        (EvaluationRun.status == EvaluationRunStatus.QUEUED)
                        & (
                            EvaluationRun.dispatched_at.is_(None)
                            | (EvaluationRun.dispatched_at < resend)
                        )
                        & (EvaluationRun.created_at < resend),
                    )
                )
            )
        )
        # A running job just claimed has a fresh heartbeat; one with none at all was claimed
        # by code before Phase 15 or never wrote one: it is checked by its start time.
        jobs = [
            job
            for job in jobs
            if job.status == JobStatus.QUEUED
            or (job.heartbeat_at or job.started_at or job.created_at) < lease
        ]
        stale_runs = [r for r in runs if r.status == EvaluationRunStatus.RUNNING]
        queued_runs = [r for r in runs if r.status == EvaluationRunStatus.QUEUED]
        stale_runs = [
            r for r in stale_runs if (r.heartbeat_at or r.started_at or r.created_at) < lease
        ]
        job_targets = [(JobKind(job.job_type.value), job.id) for job in jobs]
    for kind, job_id in job_targets:
        if await dispatcher.submit(kind, job_id):
            result.resent += 1
    for run in stale_runs:
        await evaluation.finish(run.id, INTERRUPTED)
        result.runs_failed += 1
    for run in queued_runs:
        if await dispatcher.submit(JobKind.EVALUATION, run.id):
            result.resent += 1
    if result.resent or result.runs_failed:
        logger.warning(
            "sweep found lost work",
            extra={"resent": result.resent, "runs_failed": result.runs_failed},
        )
    return result
