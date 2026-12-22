"""Telemetry helpers without a database (Phase 17)."""

import logging

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.core.config import Settings
from app.core.logging_config import JsonFormatter, RequestIdFilter
from app.core.telemetry import Gauges, add_span_processor, setup_telemetry, step, tracer
from app.generation.instrumented import InstrumentedProvider
from app.generation.providers import FakeLLMProvider, LLMConfigurationError, LLMRequest, complete


@pytest.fixture(scope="module")
def spans() -> InMemorySpanExporter:
    exporter = InMemorySpanExporter()
    setup_telemetry(Settings(_env_file=None), "knowrix-api")
    add_span_processor(SimpleSpanProcessor(exporter))
    return exporter


def test_a_step_is_a_span_and_a_failure_marks_it(spans: InMemorySpanExporter) -> None:
    spans.clear()
    with step("rerank", "retrieval.rerank", **{"knowrix.rerank.candidates": 10}):
        pass
    with pytest.raises(ValueError):
        with step("dense", "retrieval.dense"):
            raise ValueError("boom")
    ok, failed = spans.get_finished_spans()
    assert ok.name == "retrieval.rerank" and ok.attributes["knowrix.rerank.candidates"] == 10
    assert failed.attributes["error.type"] == "ValueError"
    assert failed.status.status_code == StatusCode.ERROR


@pytest.mark.anyio
async def test_a_model_call_is_a_genai_client_span(spans: InMemorySpanExporter) -> None:
    spans.clear()
    request = LLMRequest("system", [{"role": "user", "content": "q"}], 500, "low")
    await complete(InstrumentedProvider(FakeLLMProvider()), request)

    class Broken(FakeLLMProvider):
        async def stream(self, request):
            raise LLMConfigurationError("no credentials")
            yield  # pragma: no cover

    with pytest.raises(LLMConfigurationError):
        await complete(InstrumentedProvider(Broken()), request)
    good, bad = spans.get_finished_spans()
    assert good.name == "chat fake-llm-v1" and good.kind == trace.SpanKind.CLIENT
    assert good.attributes["gen_ai.request.max_tokens"] == 500
    assert good.attributes["knowrix.llm.effort"] == "low"
    assert "gen_ai.usage.input_tokens" in good.attributes
    assert bad.attributes["error.type"] == "LLMConfigurationError"
    assert bad.status.status_code == StatusCode.ERROR
    wrapped = InstrumentedProvider(FakeLLMProvider())
    assert wrapped.name == "fake" and wrapped.model == "fake-llm-v1"


def test_log_lines_carry_the_trace_and_span_ids(spans: InMemorySpanExporter) -> None:
    record = logging.LogRecord("x", logging.INFO, "f", 1, "hello", None, None)
    RequestIdFilter().filter(record)
    assert record.trace_id == "-" and record.span_id == "-"
    with tracer().start_as_current_span("work") as span:
        RequestIdFilter().filter(record)
        context = span.get_span_context()
    assert record.trace_id == format(context.trace_id, "032x")
    assert record.span_id == format(context.span_id, "016x")
    assert '"trace_id": "' + record.trace_id in JsonFormatter().format(record)


def test_gauges_report_their_latest_values() -> None:
    gauges = Gauges()
    gauges.set("knowrix.dependency.up", 1, dependency="database")
    gauges.set("knowrix.dependency.up", 0, dependency="database")
    gauges.set("knowrix.dependency.up", 1, dependency="queue")
    gauges.set("knowrix.worker.up", 1)
    observed = list(gauges.reader("knowrix.dependency.up")(None))
    assert sorted((o.attributes["dependency"], o.value) for o in observed) == [
        ("database", 0),
        ("queue", 1),
    ]
