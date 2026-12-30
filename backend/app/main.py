"""Application entry point: builds the FastAPI app and wires every part together."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.cache.answers import AnswerCache
from app.cache.embeddings import CachingEmbedder
from app.cache.retrieval import RetrievalCache
from app.cache.store import create_cache
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import configure_logging
from app.core.middleware import (
    REQUEST_ID_HEADER,
    TRACE_ID_HEADER,
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.monitoring import health_monitor, instrument_app
from app.core.ratelimit import RateLimiter
from app.core.slots import AnswerSlots
from app.core.storage import FileStorage, LocalFileStorage
from app.core.telemetry import setup_telemetry
from app.db.interface import Database, attach_database
from app.db.postgres import PostgresDatabase
from app.embeddings.base import EmbeddingModel
from app.embeddings.factory import create_embedding_model
from app.evaluation.judge import Judge, create_judge
from app.generation.instrumented import InstrumentedProvider
from app.generation.providers import LLMProvider, create_llm_provider
from app.jobs.celery_app import create_celery
from app.jobs.dispatch import CeleryDispatcher, InlineDispatcher, JobDispatcher
from app.jobs.runners import JobRunners
from app.retrieval.rerank import Reranker, create_reranker
from app.services.evaluation import recover_interrupted_runs
from app.services.ingestion import recover_interrupted_jobs

logger = logging.getLogger("knowrix")

# Room in a request for the multipart wrapping around an uploaded file (boundaries, the title).
MULTIPART_OVERHEAD_BYTES = 64 * 1024
# How long startup may spend marking interrupted processing jobs before it gives up.
RECOVERY_TIMEOUT_SECONDS = 10


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Code before `yield` runs once at startup; code after it runs once at shutdown."""
    settings: Settings = app.state.settings
    logger.info(
        "Starting %s",
        settings.app_name,
        extra={"version": settings.app_version, "environment": settings.environment},
    )
    if settings.task_backend == "inline":
        # Inline jobs ran inside this process; a restart stopped them. With Celery, jobs live
        # in workers and the workers' sweep finds abandoned ones (TD-086).
        await _recover_interrupted_jobs(app)
    # Dependency checks, waiting jobs and dead letters as metrics (Phase 17).
    async with health_monitor(app):
        yield
    # Close the database connection pool so PostgreSQL is not left with open connections.
    database = getattr(app.state, "database", None)
    if database is not None:
        await database.close()
    for resource in (
        getattr(app.state, "cache", None),
        getattr(app.state, "rate_limiter", None),
        getattr(app.state, "answer_slots", None),
    ):
        close = getattr(resource, "close", None)
        if close is not None:
            await close()
    logger.info("Shutting down %s", settings.app_name)


async def _recover_interrupted_jobs(app: FastAPI) -> None:
    """Processing and evaluation runs happen inside the server, so a restart stops them.
    Mark them failed."""
    session_factory = getattr(app.state.database, "session_factory", None)
    if session_factory is None:  # a test's fake database
        return
    try:
        async with asyncio.timeout(RECOVERY_TIMEOUT_SECONDS):
            count = await recover_interrupted_jobs(session_factory)
            runs = await recover_interrupted_runs(session_factory)
    except Exception as exc:
        # The server still starts; /health/ready reports a database that is down.
        logger.warning(
            "could not check for interrupted processing jobs",
            extra={"error_type": type(exc).__name__},
        )
        return
    if count:
        logger.warning("marked interrupted processing jobs as failed", extra={"jobs": count})
    if runs:
        logger.warning("marked interrupted evaluation runs as failed", extra={"runs": runs})


def _redis_ping(settings: Settings):
    """The readiness check for the job queue."""

    async def ping() -> None:
        client = redis.asyncio.Redis.from_url(settings.redis_url(), socket_connect_timeout=2)
        try:
            await client.ping()
        finally:
            await client.aclose()

    return ping


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
    storage: FileStorage | None = None,
    embedder: EmbeddingModel | None = None,
    reranker: Reranker | None = None,
    llm_provider: LLMProvider | None = None,
    judge: Judge | None = None,
    dispatcher: JobDispatcher | None = None,
) -> FastAPI:
    """Build a new app. Tests can pass their own settings, a fake database, a storage folder,
    an embedding model, a reranker, a language model provider, an evaluation judge and a job
    dispatcher."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)
    # Traces and metrics (TD-089): set up once per process, before anything is recorded.
    setup_telemetry(settings, "knowrix-api")
    if not settings.jwt_secret_key.get_secret_value():
        # Fail at startup with a clear message instead of on the first login.
        raise RuntimeError("Set KNOWRIX_JWT_SECRET_KEY (at least 32 characters) in backend/.env")

    if settings.llm_provider == "anthropic" and not settings.anthropic_api_key.get_secret_value():
        # Everything else works; answers fail with 503 until the key is set.
        logger.warning("KNOWRIX_ANTHROPIC_API_KEY is not set: answers are unavailable")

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
    # The embedding model from the settings. It is downloaded and loaded on first use, so
    # startup stays fast and the app starts even without network.
    model = embedder or create_embedding_model(settings)
    # Caching (TD-087): one store per app; question vectors, search results and answers.
    app.state.cache = create_cache(settings.cache_backend, settings.redis_url())
    caching = settings.cache_backend != "none"
    app.state.embedder = (
        CachingEmbedder(model, app.state.cache, settings.cache_query_embedding_ttl_seconds)
        if caching
        else model
    )
    app.state.retrieval_cache = (
        RetrievalCache(app.state.cache, settings.cache_retrieval_ttl_seconds) if caching else None
    )
    app.state.answer_cache = (
        AnswerCache(app.state.cache, settings.cache_answer_ttl_seconds) if caching else None
    )
    # Rate limits (TD-088): counted in Redis when the cache uses it, else in this process.
    app.state.rate_limiter = (
        RateLimiter(
            settings.rate_limits,
            "redis" if settings.cache_backend == "redis" else "memory",
            settings.redis_url(),
        )
        if settings.rate_limit_enabled
        else None
    )
    # Answers one user may have being written at once (KI-107), counted like the rate limits.
    app.state.answer_slots = AnswerSlots(
        settings.chat_max_concurrent_per_user,
        "redis" if settings.cache_backend == "redis" else "memory",
        settings.redis_url(),
    )
    # The reranking model (TD-082), likewise loaded on first use.
    app.state.reranker = reranker or create_reranker(settings)
    # The language model for answers (TD-083). It connects on the first answer, so the app
    # starts without network or credentials.
    # Model calls are traced and measured (GenAI conventions, Phase 17).
    app.state.llm_provider = InstrumentedProvider(llm_provider or create_llm_provider(settings))
    # The judge for evaluation runs (TD-085); it too connects only when first used.
    app.state.judge = judge or create_judge(settings)
    # Background jobs (TD-086): to the Redis queue for Celery workers, or inline in this
    # process (tests, trials). Nothing connects to Redis until the first job is sent.
    app.state.celery = None
    if dispatcher is None and settings.task_backend == "celery":
        app.state.celery = create_celery(settings)
        dispatcher = CeleryDispatcher(app.state.celery, app.state.database.session_factory)
        app.state.readiness_checks["queue"] = _redis_ping(settings)
    if dispatcher is None:
        dispatcher = InlineDispatcher()
    app.state.dispatcher = dispatcher
    app.state.job_runners = JobRunners(
        app.state.database.session_factory,
        app.state.storage,
        settings,
        # Jobs and evaluation runs use the model itself: runs measure real work, uncached.
        embedder=model,
        reranker=app.state.reranker,
        provider=app.state.llm_provider,
        judge=app.state.judge,
        dispatcher=dispatcher,
    )
    if isinstance(dispatcher, InlineDispatcher):
        dispatcher.runners = app.state.job_runners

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
        expose_headers=[REQUEST_ID_HEADER, TRACE_ID_HEADER],
    )
    app.add_middleware(RequestContextMiddleware)
    # Outermost of ours: every response, errors included, gets the security headers.
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.environment == "production")

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    # Last, so the request's trace wraps everything above (TD-089).
    instrument_app(app, settings)
    return app


app = create_app()
