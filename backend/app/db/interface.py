"""The contract every database must follow, and how a database is attached to the app."""

from typing import Protocol

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class Database(Protocol):
    """Anything with these members counts as a database to the rest of the app.

    PostgresDatabase is the real one; tests use a small fake one.
    """

    # Opens sessions. One session = one unit of work (usually one request).
    session_factory: async_sessionmaker[AsyncSession]

    async def ping(self) -> None:
        """Return normally if the database is reachable; raise an exception if it is not."""
        ...

    async def close(self) -> None:
        """Release every open connection. Called once, when the app shuts down."""
        ...


def attach_database(app: FastAPI, database: Database) -> None:
    """Make the database available to the app and register its readiness check."""
    app.state.database = database
    app.state.readiness_checks["database"] = database.ping
