"""What the job system is doing: workers (Celery's remote control), queue lengths (Redis)
and job counts (PostgreSQL). Every remote question has a short timeout, so a missing worker
or Redis gives an answer that says so instead of a hanging request."""

from typing import Any

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs.dispatch import QUEUES
from app.models import EvaluationRun, ProcessingJob

INSPECT_TIMEOUT = 1.0


async def job_counts(session: AsyncSession) -> dict[str, Any]:
    rows = await session.execute(
        select(ProcessingJob.job_type, ProcessingJob.status, func.count()).group_by(
            ProcessingJob.job_type, ProcessingJob.status
        )
    )
    counts: dict[str, dict[str, int]] = {}
    for job_type, status, count in rows:
        counts.setdefault(job_type.value, {})[status.value] = count
    dead = await session.scalar(
        select(func.count()).where(ProcessingJob.dead_lettered_at.is_not(None))
    )
    runs = await session.execute(
        select(EvaluationRun.status, func.count()).group_by(EvaluationRun.status)
    )
    counts["evaluation"] = {status.value: count for status, count in runs}
    return {"jobs": counts, "dead_letters": dead or 0}


def _workers(celery: Any) -> list[dict[str, Any]]:
    inspect = celery.control.inspect(timeout=INSPECT_TIMEOUT)
    pings = inspect.ping() or {}
    if not pings:
        return []
    active = inspect.active() or {}
    stats = inspect.stats() or {}
    queues = inspect.active_queues() or {}
    workers = []
    for name in sorted(pings):
        info = stats.get(name, {})
        workers.append(
            {
                "name": name,
                "active": len(active.get(name, [])),
                "active_tasks": [
                    {"task": task.get("name"), "record_id": (task.get("args") or [None])[0]}
                    for task in active.get(name, [])
                ],
                "concurrency": (info.get("pool") or {}).get("max-concurrency"),
                "processed": sum((info.get("total") or {}).values()),
                "queues": sorted(q.get("name") for q in queues.get(name, [])),
                "pid": info.get("pid"),
            }
        )
    return workers


def _queue_lengths(celery: Any) -> dict[str, int]:
    with celery.connection_for_read() as connection:
        client = connection.default_channel.client
        lengths = {queue: int(client.llen(queue)) for queue in QUEUES}
        # Messages a worker has taken but not finished (acknowledged after the job).
        lengths["unacknowledged"] = int(client.hlen("unacked"))
    return lengths


async def queue_status(celery: Any) -> dict[str, Any]:
    """Workers and queue lengths; `error` names what could not be reached."""
    status: dict[str, Any] = {"workers": [], "queues": {}, "error": None}
    try:
        status["queues"] = await run_in_threadpool(_queue_lengths, celery)
        status["workers"] = await run_in_threadpool(_workers, celery)
    except Exception as exc:
        status["error"] = type(exc).__name__
    return status
