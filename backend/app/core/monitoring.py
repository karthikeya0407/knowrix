"""Wiring observability into the app (Phase 17, TD-089): request traces, database spans,
Celery context propagation, `GET /metrics`, and a health monitor that turns dependency checks,
waiting jobs and dead letters into gauges (Prometheus alerts read them).
"""

import asyncio
import contextlib
import hmac
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request, Response
from opentelemetry import metrics, trace
from opentelemetry.instrumentation.celery import CeleryInstrumentor
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy.engine import EngineTracer
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.telemetry import instruments
from app.models import JobStatus, ProcessingJob

logger = logging.getLogger(__name__)

_traced_engines: set[int] = set()
_celery_instrumented = False


def instrument_app(app: FastAPI, settings: Settings) -> None:
    """Traces for every request (one per request) and database query of this app."""
    # The metrics scrape and health probes would only add noise to the traces.
    FastAPIInstrumentor.instrument_app(app, excluded_urls="metrics,health")
    engine = getattr(app.state.database, "engine", None)
    if engine is not None:
        instrument_engine(engine.sync_engine)
    instrument_celery()
    if settings.metrics_endpoint_enabled:
        app.add_api_route("/metrics", _metrics_endpoint(settings), include_in_schema=False)


def instrument_engine(sync_engine) -> None:
    """Database spans (statement with placeholders, never values) for one engine."""
    if id(sync_engine) in _traced_engines:
        return
    from opentelemetry.semconv._incubating.metrics.db_metrics import (
        create_db_client_connection_count,
    )

    meter = metrics.get_meter("opentelemetry.instrumentation.sqlalchemy")
    EngineTracer(
        trace.get_tracer("opentelemetry.instrumentation.sqlalchemy"),
        sync_engine,
        create_db_client_connection_count(meter),
    )
    _traced_engines.add(id(sync_engine))


def instrument_celery() -> None:
    """Carry the trace from the request that sends a job to the worker that runs it."""
    global _celery_instrumented
    if not _celery_instrumented:
        CeleryInstrumentor().instrument()
        _celery_instrumented = True


def _metrics_endpoint(settings: Settings):
    token = settings.metrics_token.get_secret_value()

    async def metrics_endpoint(request: Request) -> Response:
        """Prometheus text format. With KNOWRIX_METRICS_TOKEN set, a bearer token is needed."""
        if token:
            given = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            if not hmac.compare_digest(given.encode(), token.encode()):
                raise AuthenticationError("Not authenticated.")
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return metrics_endpoint


@contextlib.asynccontextmanager
async def health_monitor(app: FastAPI) -> AsyncIterator[None]:
    """Every `KNOWRIX_HEALTH_MONITOR_SECONDS`: dependency checks, waiting jobs, dead letters."""
    settings: Settings = app.state.settings
    session_factory = getattr(app.state.database, "session_factory", None)
    if session_factory is None:  # a test's fake database
        yield
        return

    async def check_once() -> None:
        gauges = instruments().gauges
        for name, check in app.state.readiness_checks.items():
            try:
                await asyncio.wait_for(check(), timeout=2.0)
                gauges.set("knowrix.dependency.up", 1, dependency=name)
            except Exception:
                gauges.set("knowrix.dependency.up", 0, dependency=name)
        try:
            async with session_factory() as session:
                waiting = await session.scalar(
                    select(func.count()).where(ProcessingJob.status == JobStatus.QUEUED)
                )
                dead = await session.scalar(
                    select(func.count()).where(ProcessingJob.dead_lettered_at.is_not(None))
                )
            gauges.set("knowrix.jobs.waiting", waiting or 0)
            gauges.set("knowrix.jobs.dead_letters", dead or 0)
        except Exception as exc:
            logger.warning("health monitor failed", extra={"error_type": type(exc).__name__})

    async def loop() -> None:
        while True:
            await check_once()
            await asyncio.sleep(settings.health_monitor_seconds)

    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
