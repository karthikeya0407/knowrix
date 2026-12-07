"""Application entry point: builds the FastAPI app and wires every part together."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import configure_logging
from app.core.middleware import (
    REQUEST_ID_HEADER,
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
)
from app.core.storage import FileStorage, LocalFileStorage
from app.db.interface import Database, attach_database
from app.db.postgres import PostgresDatabase

logger = logging.getLogger("knowrix")

# Room in a request for the multipart wrapping around an uploaded file (boundaries, the title).
MULTIPART_OVERHEAD_BYTES = 64 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Code before `yield` runs once at startup; code after it runs once at shutdown."""
    settings: Settings = app.state.settings
    logger.info(
        "Starting %s",
        settings.app_name,
        extra={"version": settings.app_version, "environment": settings.environment},
    )
    yield
    # Close the database connection pool so PostgreSQL is not left with open connections.
    database = getattr(app.state, "database", None)
    if database is not None:
        await database.close()
    logger.info("Shutting down %s", settings.app_name)


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    storage: FileStorage | None = None,
) -> FastAPI:
    """Build a new app. Tests can pass their own settings, a fake database and a storage folder."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)
    if not settings.jwt_secret_key.get_secret_value():
        # Fail at startup with a clear message instead of on the first login.
        raise RuntimeError("Set KNOWRIX_JWT_SECRET_KEY (at least 32 characters) in backend/.env")

    # Interactive docs are useful while developing but reveal the API's layout,
    # so they are switched off in production.
    show_docs = settings.environment != "production"

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json" if show_docs else None,
    )
    app.state.settings = settings
    app.state.readiness_checks = {}

    # The real PostgreSQL by default. This also registers the "database" readiness check.
    # Creating it does not connect yet, so the app still starts if the database is down.
    attach_database(app, database or PostgresDatabase(settings))
    # Uploaded files go to the local upload folder unless a test passes its own storage.
    app.state.storage = storage or LocalFileStorage(settings.upload_dir)

    # Middleware added last runs first: request ID, then CORS, then the size limit.
    # Bigger request bodies are refused with 413 while they arrive, before they fill the disk.
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_body_bytes=settings.max_upload_bytes + MULTIPART_OVERHEAD_BYTES,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
