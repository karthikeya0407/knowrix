"""What every repository can do, and how database rule violations become clean errors."""

import logging
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models import Base

logger = logging.getLogger(__name__)

# PostgreSQL error codes (SQLSTATE) for broken rules, and the message the client sees.
CONFLICT_MESSAGES = {
    "23505": "A record with these details already exists.",  # unique
    "23503": "This record is linked to other records that are missing or still in use.",  # FK
    "23001": "This record is still in use by other records.",  # ON DELETE RESTRICT
    "23514": "The data breaks a database rule.",  # check
}


def to_conflict_error(exc: IntegrityError) -> ConflictError:
    """Turn a database rule violation into a 409 error, without leaking SQL or data."""
    sqlstate = getattr(exc.orig, "sqlstate", None)
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    # The constraint name helps developers; it is logged, not sent to the client.
    logger.warning("database rule violated", extra={"sqlstate": sqlstate, "constraint": constraint})
    message = CONFLICT_MESSAGES.get(sqlstate or "", "The change conflicts with existing data.")
    return ConflictError(message)


class Repository[ModelT: Base]:
    """Database access for one table.

    Repositories never commit. The caller decides when a unit of work is complete,
    so several repository calls can be saved (or undone) together.
    """

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, record_id: uuid.UUID) -> ModelT | None:
        """Find one row by its ID, or return None."""
        return await self.session.get(self.model, record_id)

    async def add(self, record: ModelT) -> ModelT:
        """Insert a row now (not yet committed), so database rules are checked immediately."""
        self.session.add(record)
        await self.flush()
        return record

    async def delete(self, record: ModelT) -> None:
        """Delete a row now (not yet committed)."""
        await self.session.delete(record)
        await self.flush()

    async def flush(self) -> None:
        """Send pending changes to the database, turning rule violations into ConflictError."""
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise to_conflict_error(exc) from exc
