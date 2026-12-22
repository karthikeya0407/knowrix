"""Shapes for the job endpoints (administrators only, Phase 15)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models import JobStatus, JobType


class JobResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    job_type: JobType
    status: JobStatus
    attempts: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    dispatched_at: datetime | None
    started_at: datetime | None
    heartbeat_at: datetime | None
    finished_at: datetime | None
    next_attempt_at: datetime | None
    # Set when the job was given up on after a temporary failure (dead letter).
    dead_lettered_at: datetime | None


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class WorkerResponse(BaseModel):
    name: str
    active: int
    active_tasks: list[dict[str, Any]]
    concurrency: int | None
    processed: int
    queues: list[str]
    pid: int | None


class WorkerStatusResponse(BaseModel):
    # celery: a Redis queue and workers; inline: jobs run inside the API process.
    backend: str
    workers: list[WorkerResponse]
    # Messages waiting per queue, and taken but not yet finished (`unacknowledged`).
    queues: dict[str, int]
    # Jobs per type and status, evaluation runs per status, and dead letters (database).
    jobs: dict[str, dict[str, int]]
    dead_letters: int
    # What could not be reached (e.g. ConnectionError for Redis), or null.
    error: str | None
