"""Model calls in traces and metrics (Phase 17), following the OpenTelemetry GenAI semantic
conventions: a client span `chat {model}` with the operation, provider, requested and
answering model, length limit, token counts, finish reason and response id, plus the
`gen_ai.client.operation.duration` and `gen_ai.client.token.usage` metrics.

Prompts, documents and answers are never recorded (the conventions make them opt-in).
"""

import time
from collections.abc import AsyncIterator
from typing import Any

from opentelemetry.trace import SpanKind, Status, StatusCode

from app.core.telemetry import instruments, tracer
from app.generation.providers import Completed, LLMEvent, LLMProvider, LLMRequest

PROVIDER_NAMES = {"anthropic": "anthropic", "fake": "knowrix.fake"}


class InstrumentedProvider:
    """Wraps any provider; everything else is the provider's own."""

    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    @property
    def name(self) -> str:
        return self.inner.name

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMEvent]:
        model = str(getattr(self.inner, "model", "unknown"))
        provider = PROVIDER_NAMES.get(self.inner.name, self.inner.name)
        base = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": provider,
            "gen_ai.request.model": model,
        }
        # Not the current span: an async generator must not leave its context attached to the
        # caller between yields.
        span = tracer().start_span(
            f"chat {model}",
            kind=SpanKind.CLIENT,
            attributes={
                **base,
                "gen_ai.request.max_tokens": request.max_tokens,
                "knowrix.llm.effort": request.effort,
                "knowrix.llm.documents": _documents(request),
            },
        )
        started = time.perf_counter()
        ended = False

        def end(error: str | None = None) -> None:
            nonlocal ended
            if ended:
                return
            ended = True
            labels = dict(base)
            if error:
                labels["error.type"] = error
                span.set_attribute("error.type", error)
                span.set_status(Status(StatusCode.ERROR, error))
            instruments().operation_duration.record(time.perf_counter() - started, labels)
            span.end()

        try:
            async for event in self.inner.stream(request):
                if isinstance(event, Completed):
                    _completed(span, base, event.result)
                    # End now: a caller may stop reading at the result and never close us.
                    end()
                yield event
        except BaseException as exc:
            end(type(exc).__name__)
            raise
        finally:
            end()


def _documents(request: LLMRequest) -> int:
    content = request.messages[-1]["content"] if request.messages else ""
    if isinstance(content, str):
        return 0
    return sum(1 for block in content if block.get("type") == "document")


def _completed(span, base: dict[str, str], result) -> None:
    usage = result.usage
    span.set_attribute("gen_ai.response.model", result.model or "")
    span.set_attribute("gen_ai.response.finish_reasons", [result.stop_reason or ""])
    span.set_attribute("gen_ai.usage.input_tokens", usage.input_tokens)
    span.set_attribute("gen_ai.usage.output_tokens", usage.output_tokens)
    span.set_attribute("gen_ai.usage.cache_read.input_tokens", usage.cache_read_tokens)
    span.set_attribute("gen_ai.usage.cache_creation.input_tokens", usage.cache_write_tokens)
    if result.request_id:
        span.set_attribute("gen_ai.response.id", result.request_id)
    if result.fallback_used:
        span.set_attribute("knowrix.llm.fallback_used", True)
    labels = {**base, "gen_ai.response.model": result.model or ""}
    for kind, count in (("input", usage.input_tokens), ("output", usage.output_tokens)):
        if count:
            instruments().token_usage.record(count, {**labels, "gen_ai.token.type": kind})


def record_answer(
    status: str, abstention: str | None, cached: bool, model: str | None, cost: float | None
) -> None:
    """Count one answer by outcome, and what it cost."""
    instruments().answers.add(
        1, {"status": status, "abstention": abstention or "none", "cached": str(cached).lower()}
    )
    if cost:
        instruments().cost.add(cost, {"gen_ai.request.model": model or "unknown"})
