"""Observability (Phase 17, TD-089): OpenTelemetry traces and metrics.

- **Traces:** one trace per request (FastAPI instrumentation), with spans for every step:
  database queries (SQL text with placeholders, never values), question embedding, dense and
  sparse retrieval, fusion, reranking, the model call (OpenTelemetry GenAI conventions: model,
  tokens, finish reason; never the prompt or the answer), cache lookups and background jobs.
  A document's processing jobs continue the trace of the upload that queued them (Celery
  instrumentation). Exported over OTLP (Jaeger in `docker-compose.yml`), to the console, or
  nowhere.
- **Metrics:** request rate and latency per route, step durations, tokens and cost, cache
  hits, refusals, answers by outcome, jobs, errors and dependency health. Pushed over OTLP to
  Prometheus, and also served at `GET /metrics` in Prometheus's text format.

The providers are global and set once per process; every app built afterwards (tests build
many) uses them. Nothing here may record secrets, document text, questions or answers.
"""

import atexit
import contextlib
import logging
import os
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.metrics import CallbackOptions, Observation
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
)

from app.core.config import Settings

logger = logging.getLogger(__name__)

TRACER_NAME = "knowrix"
_lock = threading.Lock()
_configured: dict[str, Any] = {}

# Step durations: tens of milliseconds (database) to many seconds (a model call).
DURATION_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120)
TOKEN_BUCKETS = (1, 16, 64, 256, 1024, 4096, 16384, 65536, 262144)


def setup_telemetry(
    settings: Settings, service_name: str, span_exporter: SpanExporter | None = None
) -> None:
    """Set the global tracer and meter providers once per process. `span_exporter` (tests)
    replaces the configured trace exporter."""
    with _lock:
        if _configured:
            return
        # The stable HTTP conventions (http.server.request.duration in seconds, http.route,
        # http.response.status_code), read once by the instrumentations.
        os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "http")
        resource = Resource.create(
            {
                "service.name": service_name,
                "service.namespace": "knowrix",
                "service.version": settings.app_version,
                "deployment.environment.name": settings.environment,
            }
        )
        tracer_provider = TracerProvider(resource=resource)
        if span_exporter is not None:
            tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))
        elif settings.tracing_exporter == "otlp":
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            tracer_provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otlp_traces_endpoint))
            )
        elif settings.tracing_exporter == "console":
            tracer_provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(tracer_provider)

        readers: list[MetricReader] = []
        if settings.metrics_endpoint_enabled:
            readers.append(PrometheusMetricReader())
        if settings.metrics_otlp_endpoint:
            from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
                OTLPMetricExporter,
            )

            readers.append(
                PeriodicExportingMetricReader(
                    OTLPMetricExporter(endpoint=settings.metrics_otlp_endpoint),
                    export_interval_millis=int(settings.metrics_export_seconds * 1000),
                )
            )
        meter_provider = MeterProvider(resource=resource, metric_readers=readers)
        metrics.set_meter_provider(meter_provider)
        _configured.update(tracer=tracer_provider, meter=meter_provider, service=service_name)
        # Send what is buffered when the process ends.
        atexit.register(shutdown_telemetry)
        logger.info(
            "telemetry configured",
            extra={
                "service": service_name,
                "traces": "test" if span_exporter else settings.tracing_exporter,
                "metrics_push": bool(settings.metrics_otlp_endpoint),
            },
        )


def shutdown_telemetry() -> None:
    """Send what is buffered (called at process exit)."""
    for name in ("tracer", "meter"):
        provider = _configured.get(name)
        if provider is not None:
            provider.shutdown()


def add_span_processor(processor) -> None:
    """Attach another span processor to the configured provider (tests collect spans)."""
    provider = _configured.get("tracer")
    if provider is not None:
        provider.add_span_processor(processor)


def tracer() -> trace.Tracer:
    return trace.get_tracer(TRACER_NAME)


@dataclass
class Gauges:
    """Values read when metrics are collected (set by the health monitor or the worker)."""

    values: dict[tuple[str, tuple[tuple[str, str], ...]], float] = field(default_factory=dict)

    def set(self, name: str, value: float, **attributes: str) -> None:
        self.values[(name, tuple(sorted(attributes.items())))] = value

    def reader(self, name: str) -> Callable[[CallbackOptions], Iterable[Observation]]:
        def observe(options: CallbackOptions) -> Iterable[Observation]:
            for (metric, attributes), value in list(self.values.items()):
                if metric == name:
                    yield Observation(value, dict(attributes))

        return observe


class Instruments:
    """Every metric Knowrix records, created once (OpenTelemetry names; Prometheus turns the
    dots into underscores and adds unit suffixes)."""

    def __init__(self) -> None:
        meter = metrics.get_meter(TRACER_NAME)
        self.gauges = Gauges()
        self.step_duration = meter.create_histogram(
            "knowrix.step.duration",
            unit="s",
            description="Duration of one pipeline step (embedding, dense, sparse, fusion, rerank, "
            "context, generation, ingestion job, embedding job, ...)",
            explicit_bucket_boundaries_advisory=DURATION_BUCKETS,
        )
        self.operation_duration = meter.create_histogram(
            "gen_ai.client.operation.duration",
            unit="s",
            description="GenAI operation duration",
            explicit_bucket_boundaries_advisory=DURATION_BUCKETS,
        )
        self.token_usage = meter.create_histogram(
            "gen_ai.client.token.usage",
            unit="{token}",
            description="Tokens used per model call, by type (input, output)",
            explicit_bucket_boundaries_advisory=TOKEN_BUCKETS,
        )
        self.cost = meter.create_counter(
            "knowrix.llm.cost_usd", unit="", description="What model calls cost, in US dollars"
        )
        self.answers = meter.create_counter(
            "knowrix.answers", unit="", description="Answers by status and abstention reason"
        )
        self.cache = meter.create_counter(
            "knowrix.cache.requests", unit="", description="Cache lookups by kind and result"
        )
        self.rate_limited = meter.create_counter(
            "knowrix.rate_limit.rejections", unit="", description="Requests refused by group"
        )
        self.jobs = meter.create_counter(
            "knowrix.jobs", unit="", description="Background jobs by kind and outcome"
        )
        self.errors = meter.create_counter(
            "knowrix.errors", unit="", description="Error responses by code and HTTP status"
        )
        for name, description in (
            ("knowrix.dependency.up", "1 when a dependency answers its health check, else 0"),
            ("knowrix.jobs.waiting", "Document jobs queued or waiting to be tried again"),
            ("knowrix.jobs.dead_letters", "Jobs given up on and not dealt with yet"),
            ("knowrix.queue.length", "Messages waiting in a Redis queue"),
            ("knowrix.worker.up", "1 while a worker process is running"),
        ):
            meter.create_observable_gauge(
                name, callbacks=[self.gauges.reader(name)], unit="", description=description
            )


_instruments: Instruments | None = None


def instruments() -> Instruments:
    """The process's instruments (created on first use, after `setup_telemetry`)."""
    global _instruments
    if _instruments is None:
        _instruments = Instruments()
    return _instruments


@contextlib.contextmanager
def step(name: str, span_name: str | None = None, **attributes: Any) -> Iterator[trace.Span]:
    """A span for one pipeline step, and its duration in `knowrix.step.duration` (attribute
    `step`). An exception marks the span failed and is raised again."""
    started = time.perf_counter()
    error = None
    with tracer().start_as_current_span(span_name or name, attributes=attributes) as span:
        try:
            yield span
        except BaseException as exc:
            error = type(exc).__name__
            span.set_attribute("error.type", error)
            raise
        finally:
            labels = {"step": name}
            if error:
                labels["error.type"] = error
            instruments().step_duration.record(time.perf_counter() - started, labels)
