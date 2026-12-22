"""The background worker (Phase 15, TD-086): runs document processing and evaluation runs
taken from the Redis queue. Start it from the backend folder (Docker running):

    uv run python -m celery -A app.worker worker --pool threads --concurrency 2 \
        --queues ingestion,embedding,evaluation --loglevel INFO

(`python -m celery`, not `celery.exe`: Smart App Control blocks uv's launchers, KI-005.) On
Windows use the `threads` or `solo` pool; Celery's default `prefork` pool does not work there.
Several workers may run at once, on one machine or several.

At startup, and every `KNOWRIX_JOB_SWEEP_SECONDS`, the worker looks for abandoned or lost jobs
(`app/jobs/sweep.py`).
"""

import logging
from typing import Any

from celery.signals import worker_ready, worker_shutdown

from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.jobs.celery_app import create_celery
from app.jobs.worker_runtime import WorkerRuntime, register_tasks

logger = logging.getLogger("knowrix.worker")

settings = get_settings()
configure_logging(settings.log_level, settings.log_format)
celery_app = create_celery(settings)
celery_app.conf.worker_concurrency = settings.worker_concurrency
runtime = WorkerRuntime(settings, celery_app)
tasks = register_tasks(celery_app, runtime)


@worker_ready.connect
def _on_ready(**_: Any) -> None:
    runtime.start_sweeping()
    logger.info("worker ready", extra={"concurrency": settings.worker_concurrency})


@worker_shutdown.connect
def _on_shutdown(**_: Any) -> None:
    runtime.stop()
