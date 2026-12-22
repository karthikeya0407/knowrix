"""What every background job shares: how long to wait before a new try, heartbeats, and when
a running job counts as abandoned."""

import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings

logger = logging.getLogger(__name__)

# A queued try may start this early (clock differences between the API and a worker).
EARLY_START_TOLERANCE = timedelta(seconds=5)


def retry_delay(settings: Settings, attempts: int) -> float:
    """Seconds to wait before the next try, after `attempts` tries: base × 4^(attempts − 1)."""
    return settings.job_retry_base_seconds * 4 ** max(0, attempts - 1)


def now() -> datetime:
    return datetime.now(UTC)


def is_abandoned(
    heartbeat_at: datetime | None, started_at: datetime | None, settings: Settings
) -> bool:
    """A running job whose worker has not given a sign of life within the lease."""
    last = heartbeat_at or started_at
    return last is None or last < now() - timedelta(seconds=settings.job_lease_seconds)


def started_too_early(next_attempt_at: datetime | None) -> bool:
    return next_attempt_at is not None and next_attempt_at > now() + EARLY_START_TOLERANCE


@contextlib.asynccontextmanager
async def heartbeat(
    session_factory: async_sessionmaker[AsyncSession],
    model: type,
    record_id: uuid.UUID,
    seconds: float,
) -> AsyncIterator[None]:
    """While the block runs, write `heartbeat_at = now()` on the record every `seconds`, in a
    session of its own. A failed write is logged and tried again at the next beat."""

    async def beat() -> None:
        while True:
            await asyncio.sleep(seconds)
            try:
                async with session_factory() as session:
                    await session.execute(
                        update(model).where(model.id == record_id).values(heartbeat_at=func.now())
                    )
                    await session.commit()
            except Exception as exc:
                logger.warning(
                    "heartbeat failed",
                    extra={"record_id": str(record_id), "error_type": type(exc).__name__},
                )

    task = asyncio.create_task(beat())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
