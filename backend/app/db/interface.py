"""The contract every database must follow, and how a database is attached to the app."""

from typing import Protocol

from fastapi import FastAPI


class Database(Protocol):
    """Anything with these two async methods counts as a database to the rest of the app.

    Phase 2 adds the real PostgreSQL implementation; tests use a small fake one.
    """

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
