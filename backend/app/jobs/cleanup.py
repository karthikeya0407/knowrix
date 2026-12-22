"""Tidying up, run by workers every `KNOWRIX_CLEANUP_SECONDS` (Phase 15):

- refresh tokens that expired more than a day ago (KI-018). A token that is still valid, even
  if revoked, is kept: a revoked token presented again is how theft is noticed (TD-036).
- stored files that no document version points to (KI-021), left behind on purpose when a
  removal failed or a process stopped between saving a file and committing its row (TD-047).
  Only files with the names the app gives, older than `KNOWRIX_CLEANUP_FILE_AGE_SECONDS`
  (a day), so a file whose upload is still being committed is never touched.

Two workers doing this at once is harmless: deleting what is already gone is not an error.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.models import DocumentVersion, RefreshToken

logger = logging.getLogger(__name__)

TOKEN_GRACE = timedelta(days=1)
LOOKUP_BATCH = 500


@dataclass
class CleanupResult:
    tokens: int = 0
    files: int = 0


async def clean_up(
    session_factory: async_sessionmaker[AsyncSession], storage: object, settings: Settings
) -> CleanupResult:
    result = CleanupResult()
    async with session_factory() as session:
        deleted = await session.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < func.now() - TOKEN_GRACE)
        )
        await session.commit()
        result.tokens = deleted.rowcount or 0
    if isinstance(storage, LocalFileStorage):
        keys = await storage.stored_keys(settings.cleanup_file_age_seconds)
        used: set[str] = set()
        async with session_factory() as session:
            for start in range(0, len(keys), LOOKUP_BATCH):
                batch = keys[start : start + LOOKUP_BATCH]
                used |= set(
                    await session.scalars(
                        select(DocumentVersion.storage_path).where(
                            DocumentVersion.storage_path.in_(batch)
                        )
                    )
                )
        for key in keys:
            if key not in used:
                await storage.delete(key)
                result.files += 1
    if result.tokens or result.files:
        logger.info(
            "clean-up finished",
            extra={"tokens_deleted": result.tokens, "files_deleted": result.files},
        )
    return result
