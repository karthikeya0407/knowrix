"""Job endpoints (Phase 15, administrators only): every document job with its tries and
errors, dead letters, sending a failed job again, and the workers and queues."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status

from app.api.dependencies import DispatcherDep, SettingsDep, require_role
from app.db.session import SessionDep
from app.jobs import monitor
from app.jobs.dispatch import JobKind
from app.models import JobStatus, User
from app.schemas.jobs import JobListResponse, JobResponse, WorkerStatusResponse
from app.services.documents import ADMIN_ROLE
from app.services.jobs import JobService

router = APIRouter(prefix="/jobs", tags=["jobs"])

Administrator = Annotated[User, Depends(require_role(ADMIN_ROLE))]


@router.get("", response_model=JobListResponse)
async def list_jobs(
    user: Administrator,
    session: SessionDep,
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
    dead_letters: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobListResponse:
    """Document jobs of every user, newest first. `dead_letters=true`: only jobs given up on
    after a temporary failure that nobody has dealt with yet."""
    return await JobService(session).list_jobs(status_filter, dead_letters, limit, offset)


@router.post("/{job_id}/retry", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_job(
    job_id: uuid.UUID,
    user: Administrator,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    dispatcher: DispatcherDep,
) -> JobResponse:
    """Process the failed job's document version again from the start (a new ingestion job,
    with its own tries). Only for the newest version, and only when nothing is running."""
    job = await JobService(session).retry(job_id, user.id)
    await dispatcher.submit(JobKind.INGESTION, job.id, background=background_tasks)
    return job


@router.get("/workers", response_model=WorkerStatusResponse)
async def workers(
    request: Request, user: Administrator, session: SessionDep, settings: SettingsDep
) -> WorkerStatusResponse:
    """Running workers and what they do, queue lengths, job counts and dead letters."""
    counts = await monitor.job_counts(session)
    celery = request.app.state.celery
    queues = (
        await monitor.queue_status(celery)
        if celery is not None
        else {"workers": [], "queues": {}, "error": None}
    )
    return WorkerStatusResponse(backend=settings.task_backend, **queues, **counts)
