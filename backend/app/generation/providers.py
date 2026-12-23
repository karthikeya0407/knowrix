"""Language model providers behind one interface (TD-083).

A provider takes a request (system prompt, messages with documents, limits) and yields a
stream of events: text as it is written, citations as they arrive, and finally the complete
result (text blocks with their citations, stop reason, model, token usage). Answers without
streaming simply wait for the final event.

- `AnthropicProvider`: Claude through the official `anthropic` SDK (async, streaming, the
  SDK's own retries and timeouts, optional server-side refusal fallback).
- `FakeLLMProvider`: a deterministic stand-in for tests and keyless development. It cites the
  first sentence of the first document, and reacts to trigger phrases in the question so
  tests can reach every path ("fake:not-found", "fake:uncited", "fake:bad-citation",
  "fake:refuse").
"""

import re
from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from app.generation.prompts import NOT_FOUND_SENTENCE

if TYPE_CHECKING:
    from app.core.config import Settings

REFUSAL_FALLBACK_BETA = "server-side-fallback-2026-07-01"
NO_CREDENTIALS = "no Anthropic credentials found (`ant auth login` or ANTHROPIC_API_KEY)"


@dataclass(frozen=True)
class LLMRequest:
    system: str
    messages: list[dict[str, Any]]
    max_tokens: int
    effort: str = "medium"


@dataclass(frozen=True)
class RawCitation:
    """A citation as the model returned it: which document (0-based) and which characters
    of that document's text (end exclusive)."""

    document_index: int
    start: int
    end: int
    cited_text: str


@dataclass(frozen=True)
class TextPart:
    text: str
    citations: list[RawCitation] = field(default_factory=list)


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass(frozen=True)
class LLMResult:
    parts: list[TextPart]
    stop_reason: str | None
    model: str
    usage: Usage
    request_id: str | None = None
    refusal_category: str | None = None
    # True when a fallback model answered after the requested model declined.
    fallback_used: bool = False


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class CitationDelta:
    citation: RawCitation


@dataclass(frozen=True)
class Completed:
    result: LLMResult


LLMEvent = TextDelta | CitationDelta | Completed


class LLMError(Exception):
    """The model could not produce an answer. The message is safe to log (no secrets, no
    document text); users get a fixed message."""


class LLMUnavailableError(LLMError):
    """Temporary: network, timeout, rate limit or a server error, after the SDK's retries."""


class LLMConfigurationError(LLMError):
    """Needs a fix on our side: missing or invalid credentials, unknown model, bad request."""


class LLMProvider(Protocol):
    @property
    def name(self) -> str: ...

    def stream(self, request: LLMRequest) -> AsyncIterator[LLMEvent]: ...


async def complete(provider: LLMProvider, request: LLMRequest) -> LLMResult:
    """Run a request to the end and return its result."""
    async for event in provider.stream(request):
        if isinstance(event, Completed):
            return event.result
    raise LLMError("the provider ended without a result")


# --- Claude ---------------------------------------------------------------------------------


@contextmanager
def claude_errors() -> Iterator[None]:
    """The SDK's errors as ours: temporary ones, and ones that need a fix on our side."""
    import anthropic

    try:
        yield
    except (anthropic.RateLimitError, anthropic.APIConnectionError) as exc:
        raise LLMUnavailableError(type(exc).__name__) from exc
    except anthropic.APIStatusError as exc:
        if exc.status_code >= 500 or exc.status_code in (408, 409):
            raise LLMUnavailableError(f"{type(exc).__name__} {exc.status_code}") from exc
        raise LLMConfigurationError(f"{type(exc).__name__} {exc.status_code}") from exc
    except anthropic.AnthropicError as exc:
        if "Credentials" in type(exc).__name__:  # no usable credentials, found locally
            raise LLMConfigurationError(NO_CREDENTIALS) from exc
        raise LLMConfigurationError(type(exc).__name__) from exc
    except TypeError as exc:
        # The SDK refuses locally, before sending anything, when it finds no credentials.
        if "authentication" not in str(exc):
            raise
        raise LLMConfigurationError(NO_CREDENTIALS) from exc


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str,
        *,
        api_key: str = "",
        timeout: float = 120.0,
        max_retries: int = 2,
        refusal_fallback: bool = True,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.refusal_fallback = refusal_fallback
        self._client = None

    def _get_client(self):
        if self._client is None:
            import anthropic

            # No key given: the SDK resolves ANTHROPIC_API_KEY or an `ant auth login` profile.
            self._client = anthropic.AsyncAnthropic(
                api_key=self.api_key or None, timeout=self.timeout, max_retries=self.max_retries
            )
        return self._client

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMEvent]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": request.messages,
            "output_config": {"effort": request.effort},
        }
        if self.refusal_fallback:
            # On a safety decline the API reruns the request on a fallback model chosen for
            # the refusal category, inside the same call.
            kwargs["betas"] = [REFUSAL_FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        with claude_errors():
            client = self._get_client()
            async with client.beta.messages.stream(**kwargs) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield TextDelta(event.text)
                    elif event.type == "citation":
                        citation = _raw_citation(event.citation)
                        if citation is not None:
                            yield CitationDelta(citation)
                final = await stream.get_final_message()
        yield Completed(_result(final))


def _raw_citation(citation: Any) -> RawCitation | None:
    """Plain-text documents give character locations; anything else is ignored."""
    if getattr(citation, "type", None) != "char_location":
        return None
    return RawCitation(
        document_index=citation.document_index,
        start=citation.start_char_index,
        end=citation.end_char_index,
        cited_text=citation.cited_text,
    )


def _result(message: Any) -> LLMResult:
    parts = []
    for block in message.content:
        if block.type != "text":  # thinking, fallback markers: not part of the answer
            continue
        citations = [c for c in map(_raw_citation, block.citations or []) if c is not None]
        parts.append(TextPart(block.text, citations))
    usage = message.usage
    details = getattr(message, "stop_details", None)
    fallback_used = any(
        getattr(entry, "type", None) == "fallback_message"
        for entry in (getattr(usage, "iterations", None) or [])
    )
    return LLMResult(
        parts=parts,
        stop_reason=message.stop_reason,
        model=message.model,
        usage=Usage(
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            cache_read_tokens=usage.cache_read_input_tokens or 0,
            cache_write_tokens=usage.cache_creation_input_tokens or 0,
        ),
        request_id=getattr(message, "_request_id", None),
        refusal_category=getattr(details, "category", None) if details else None,
        fallback_used=fallback_used,
    )


# --- stand-in -------------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _documents(messages: Sequence[dict[str, Any]]) -> list[str]:
    content = messages[-1]["content"]
    if isinstance(content, str):
        return []
    return [block["source"]["data"] for block in content if block.get("type") == "document"]


def _question(messages: Sequence[dict[str, Any]]) -> str:
    content = messages[-1]["content"]
    if isinstance(content, str):
        return content
    return " ".join(block["text"] for block in content if block.get("type") == "text")


class FakeLLMProvider:
    """Deterministic answers without a model (tests, development without a key)."""

    name = "fake"
    model = "fake-llm-v1"

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMEvent]:
        documents = _documents(request.messages)
        question = _question(request.messages)
        stop_reason = "end_turn"
        category = None
        if "fake:refuse" in question:
            parts: list[TextPart] = []
            stop_reason, category = "refusal", "general_harms"
        elif "fake:not-found" in question or not documents:
            parts = [TextPart(f"{NOT_FOUND_SENTENCE} The documents do not mention this.")]
        elif "fake:bad-citation" in question:
            # A citation that does not match its document: the answer checker rejects it.
            wrong = RawCitation(0, 0, 10, "not in the document")
            parts = [TextPart("Every employee receives a company car after one year.", [wrong])]
        else:
            text = documents[0]
            chosen = _best_sentence(text, question)
            start = text.index(chosen)
            citation = RawCitation(0, start, start + len(chosen), chosen)
            parts = [TextPart("According to your documents, "), TextPart(chosen, [citation])]
            if "fake:uncited" in question:
                parts.append(
                    TextPart(
                        " In addition, every team also receives a yearly bonus that is paid "
                        "in December to all employees."
                    )
                )
        for part in parts:
            for word in re.findall(r"\S+\s*|\s+", part.text):
                yield TextDelta(word)
            for citation in part.citations:
                yield CitationDelta(citation)
        words = sum(len(document.split()) for document in documents) + len(question.split())
        yield Completed(
            LLMResult(
                parts=parts,
                stop_reason=stop_reason,
                model=self.model,
                usage=Usage(
                    input_tokens=words * 4 // 3 + 200,
                    output_tokens=sum(len(p.text.split()) for p in parts) * 4 // 3,
                ),
                refusal_category=category,
            )
        )


def create_llm_provider(settings: "Settings") -> LLMProvider:
    """The configured provider. Nothing connects until the first answer."""
    if settings.llm_provider == "fake":
        return FakeLLMProvider()
    return AnthropicProvider(
        settings.llm_model,
        api_key=settings.anthropic_api_key.get_secret_value(),
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        refusal_fallback=settings.llm_refusal_fallback,
    )


def _best_sentence(text: str, question: str) -> str:
    """The stand-in's quote: the sentence of the passage sharing the most words with the
    question (the first one on a tie), skipping fragments such as an initial ("K.") or a lone
    heading, so answers without a key are still sensible."""
    sentences = [
        part.strip()
        for block in re.split(r"\n\s*\n", text)
        for part in _SENTENCE_END.split(block)
        if part.strip()
    ]
    wanted = {w for w in re.findall(r"[a-z0-9]{3,}", question.lower())}
    full = [sentence for sentence in sentences if len(sentence.split()) >= 4] or sentences
    if not full:
        return text.strip()
    scores = [len(wanted & set(re.findall(r"[a-z0-9]{3,}", s.lower()))) for s in full]
    return full[scores.index(max(scores))]
