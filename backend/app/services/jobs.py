"""Administering document jobs (Phase 15): listing them and starting a failed one again."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, InvalidRequestError, NotFoundError
from app.models import DocumentStatus, JobStatus, ProcessingJob
from app.repositories.audit import AuditEventRepository
from app.repositories.documents import (
    DocumentRepository,
    DocumentVersionRepository,
    ProcessingJobRepository,
)
from app.schemas.jobs import JobListResponse, JobResponse
from app.services.ingestion import new_job

JOB_NOT_FOUND = "Job not found."


class JobService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.jobs = ProcessingJobRepository(session)
        self.versions = DocumentVersionRepository(session)

    async def list_jobs(
        self, status: JobStatus | None, dead_letters: bool, limit: int, offset: int
    ) -> JobListResponse:
        rows = await self.jobs.page(status, dead_letters, limit, offset)
        return JobListResponse(
            items=[_job(job, version.document_id, version.version_number) for job, version in rows],
            total=await self.jobs.count(status, dead_letters),
            limit=limit,
            offset=offset,
        )

    async def retry(self, job_id: uuid.UUID, actor_id: uuid.UUID) -> JobResponse:
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError(JOB_NOT_FOUND)
        version = await self.versions.get(job.document_version_id)
        if version is None:
            raise NotFoundError(JOB_NOT_FOUND)
        # Lock order: document, then jobs (as in processing).
        document = await DocumentRepository(self.session).get_visible(
            version.document_id, None, for_update=True
        )
        if document is None:
            raise NotFoundError(JOB_NOT_FOUND)
        if job.status != JobStatus.FAILED:
            raise InvalidRequestError("Only a failed job can be tried again.")
        if await self.versions.latest_number(document.id) != version.version_number:
            raise InvalidRequestError("A newer version of this document exists; process that.")
        jobs = await self.jobs.for_version(version.id)
        if any(j.status in (JobStatus.QUEUED, JobStatus.RUNNING) for j in jobs):
            raise ConflictError("The document is already being processed.")
        for old in jobs:
            old.dead_lettered_at = None
        created = await self.jobs.add(new_job(version.id))
        document.status = DocumentStatus.UPLOADED
        await AuditEventRepository(self.session).record(
            "document.processing_requested",
            actor_id=actor_id,
            target_type="document",
            target_id=document.id,
            details={"version": version.version_number, "retry_of": str(job.id)},
        )
        await self.session.commit()
        return _job(created, document.id, version.version_number)


def _job(job: ProcessingJob, document_id: uuid.UUID, version_number: int) -> JobResponse:
    return JobResponse(
        id=job.id,
        document_id=document_id,
        version_number=version_number,
        job_type=job.job_type,
        status=job.status,
        attempts=job.attempts,
        error_code=job.error_code,
        error_message=job.error_message,
        created_at=job.created_at,
        dispatched_at=job.dispatched_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        finished_at=job.finished_at,
        next_attempt_at=job.next_attempt_at,
        dead_lettered_at=job.dead_lettered_at,
    )
