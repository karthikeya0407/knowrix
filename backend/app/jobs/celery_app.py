"""The Celery application: Redis as the broker, no result store (job status lives in
PostgreSQL), and settings that make a lost worker lose no job (TD-086)."""

from celery import Celery

from app.core.config import Settings
from app.jobs.dispatch import QUEUES, JobKind, task_name


def create_celery(settings: Settings) -> Celery:
    celery = Celery("knowrix", broker=settings.redis_url())
    celery.conf.update(
        # A message is removed from the queue only after its job ran; a worker that dies
        # mid-job leaves it to be delivered again (the job's claim makes that harmless).
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        # Take one message at a time, so jobs spread over workers instead of queuing in one.
        worker_prefetch_multiplier=1,
        task_ignore_result=True,
        # JSON only: a message can never carry executable data (pickle stays off, Phase 18).
        task_serializer="json",
        accept_content=["json"],
        task_default_queue=QUEUES[0],
        # Each kind has its own queue.
        task_routes={task_name(kind): {"queue": kind.value} for kind in JobKind},
        # A request that sends a job waits at most about two seconds when Redis is down.
        broker_connection_timeout=1,
        broker_connection_retry_on_startup=True,
        # Redis gives an unacknowledged message to another worker after this long. Longer
        # than any job, or a slow job would run twice (the claim would skip the second).
        broker_transport_options={"visibility_timeout": 3 * 3600},
        worker_hijack_root_logger=False,
        worker_send_task_events=True,
        task_send_sent_event=False,
        enable_utc=True,
    )
    return celery
