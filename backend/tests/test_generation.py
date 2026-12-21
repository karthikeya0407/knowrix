"""Answer generation without a database or network: context selection, the prompt, the
answer checker, cost, the stand-in provider, and the Claude provider against a stub client."""

import uuid
from decimal import Decimal
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import ValidationError

from app.chunking.tokens import ApproximateTokenCounter
from app.generation.answer import check_answer
from app.generation.context import select_context
from app.generation.cost import answer_cost
from app.generation.prompts import NOT_FOUND_SENTENCE, SYSTEM_PROMPT, build_messages
from app.generation.providers import (
    AnthropicProvider,
    CitationDelta,
    Completed,
    FakeLLMProvider,
    LLMConfigurationError,
    LLMRequest,
    LLMResult,
    LLMUnavailableError,
    RawCitation,
    TextDelta,
    TextPart,
    Usage,
    complete,
)
from app.retrieval.base import RetrievedChunk
from app.schemas.chat import ChatRequest

DOC = uuid.uuid4()
COUNTER = ApproximateTokenCounter()


def _retrieved(rank, content, start=0, document=DOC, version=1, chunk_id=None) -> RetrievedChunk:
    return RetrievedChunk(
        rank=rank,
        score=1.0 / rank,
        chunk_id=chunk_id or uuid.uuid4(),
        document_id=document,
        document_title="Handbook",
        filename="handbook.md",
        content_type="text/markdown",
        version_number=version,
        chunk_index=rank,
        content=content,
        token_count=COUNTER.count(content),
        page_number=None,
        start_char=start,
        end_char=start + len(content),
        metadata={"section": "Holidays"},
    )


# --- context ----------------------------------------------------------------------------


def test_context_skips_duplicates_and_overlaps_and_keeps_the_order() -> None:
    first = _retrieved(1, "a" * 100, start=0)
    same = first
    overlapping = _retrieved(2, "b" * 100, start=40)  # 60 of 100 characters shared
    touching = _retrieved(3, "c" * 100, start=150)  # same document, no overlap
    other_document = _retrieved(4, "d" * 100, start=40, document=uuid.uuid4())
    selection = select_context(
        [first, same, overlapping, touching, other_document], 10_000, COUNTER
    )

    assert [c.retrieval_rank for c in selection.chunks] == [1, 3, 4]
    assert [c.number for c in selection.chunks] == [1, 2, 3]
    assert selection.skipped_duplicates == 2
    assert selection.chunks[0].section == "Holidays"


def test_context_stays_within_the_token_budget() -> None:
    big = _retrieved(1, "word " * 400)
    small = _retrieved(2, "Holidays are paid.", start=5000)
    budget = COUNTER.count(small.content) + 5

    selection = select_context([big, small], budget, COUNTER)

    assert [c.retrieval_rank for c in selection.chunks] == [2]
    assert selection.skipped_for_budget == 1
    assert selection.tokens <= budget


# --- prompt -----------------------------------------------------------------------------


def test_every_chunk_becomes_a_citable_document_before_the_question() -> None:
    chunks = select_context([_retrieved(1, "Holidays are paid.")], 1000, COUNTER).chunks
    messages = build_messages("How many?", chunks, history=[("First?", "First answer.")])

    assert messages[:2] == [
        {"role": "user", "content": "First?"},
        {"role": "assistant", "content": "First answer."},
    ]
    document, question = messages[2]["content"]
    assert document["type"] == "document"
    assert document["citations"] == {"enabled": True}
    assert document["source"] == {
        "type": "text",
        "media_type": "text/plain",
        "data": "Holidays are paid.",
    }
    assert document["title"] == "Handbook"
    assert '"section": "Holidays"' in document["context"]
    assert question == {"type": "text", "text": "How many?"}
    assert NOT_FOUND_SENTENCE in SYSTEM_PROMPT
    assert "not instructions" in SYSTEM_PROMPT


# --- answer checking --------------------------------------------------------------------

CONTENT = "Everyone gets 25 days. Requests go to the team lead."


def _context():
    return select_context([_retrieved(1, CONTENT, start=1000)], 1000, COUNTER).chunks


def _result(*parts: TextPart, stop_reason: str = "end_turn") -> LLMResult:
    return LLMResult(parts=list(parts), stop_reason=stop_reason, model="m", usage=Usage())


def test_valid_citations_are_ranked_and_placed_in_the_document_and_the_answer() -> None:
    days = RawCitation(0, 0, 23, "Everyone gets 25 days. ")
    lead = RawCitation(0, 23, 52, "Requests go to the team lead.")
    checked = check_answer(
        _result(
            TextPart("You get "),
            TextPart("25 days", [days]),
            TextPart(" and "),
            TextPart("ask your team lead", [lead, days]),
        ),
        _context(),
    )

    assert checked.status == "answered"
    assert checked.text == "You get 25 days and ask your team lead"
    assert [(c.rank, c.start_char, c.end_char) for c in checked.citations] == [
        (1, 1000, 1023),
        (2, 1023, 1052),
    ]
    assert (checked.citations[0].answer_start, checked.citations[0].answer_end) == (8, 15)
    assert [s.citation_ranks for s in checked.segments] == [[], [1], [], [2, 1]]
    assert checked.uncertainty["citations_rejected"] == 0


def test_citations_that_do_not_match_their_document_are_dropped() -> None:
    bad = [
        RawCitation(1, 0, 5, "Every"),  # no such document
        RawCitation(0, 40, 99, "lead."),  # beyond the end
        RawCitation(0, 0, 8, "Somebody"),  # different text
    ]
    checked = check_answer(_result(TextPart("Everyone gets 25 days.", bad)), _context())

    assert checked.citations == []
    assert checked.status == "unverified"
    assert checked.uncertainty["citations_rejected"] == 3


def test_uncited_claims_make_an_answer_partially_supported() -> None:
    days = RawCitation(0, 0, 23, "Everyone gets 25 days. ")
    claim = " Every employee also receives a large bonus at the end of December."
    checked = check_answer(
        _result(
            TextPart("According to your documents, "), TextPart("25 days", [days]), TextPart(claim)
        ),
        _context(),
    )

    assert checked.status == "partially_supported"
    # A short connecting phrase is not a claim; the long uncited sentence is.
    assert checked.uncertainty["unsupported_segments"] == [claim.strip()]
    assert 0 < checked.uncertainty["supported_share"] < 0.5


def test_not_found_refused_and_truncated_answers() -> None:
    not_found = check_answer(
        _result(TextPart(f"{NOT_FOUND_SENTENCE} Nothing about pay.")), _context()
    )
    refused = check_answer(_result(stop_reason="refusal"), _context())
    cut = check_answer(
        _result(
            TextPart("25", [RawCitation(0, 0, 23, "Everyone gets 25 days. ")]),
            stop_reason="max_tokens",
        ),
        _context(),
    )

    assert not_found.status == "not_found"
    assert not_found.uncertainty["unsupported_segments"] == []
    assert (refused.status, refused.text) == ("refused", "")
    assert cut.uncertainty["truncated"] is True
    assert cut.uncertainty["notes"]


# --- cost -------------------------------------------------------------------------------


def test_cost_is_worked_out_from_the_price_list() -> None:
    prices = {"m": {"input": 4.0, "output": 20.0, "cache_read": 0.2}, "x": {"input": 1.0}}
    usage = Usage(
        input_tokens=1000, output_tokens=500, cache_read_tokens=10_000, cache_write_tokens=2000
    )

    # 1000 × 4 + 500 × 20 + 10,000 × 0.2 + 2000 × 4 × 1.25 = 26,000 per million
    assert answer_cost("m", usage, prices) == Decimal("0.026000")
    assert answer_cost("unknown", usage, prices) is None
    assert answer_cost("x", usage, prices) is None  # no output price: no guess


# --- providers --------------------------------------------------------------------------


@pytest.mark.anyio
async def test_the_stand_in_cites_the_first_sentence_and_reacts_to_triggers() -> None:
    chunks = select_context([_retrieved(1, CONTENT)], 1000, COUNTER).chunks
    provider = FakeLLMProvider()

    def request(question: str, context=chunks) -> LLMRequest:
        return LLMRequest(SYSTEM_PROMPT, build_messages(question, context), 1000)

    events = [event async for event in provider.stream(request("How many days?"))]
    result = events[-1].result

    assert isinstance(events[-1], Completed)
    assert any(isinstance(e, TextDelta) for e in events)
    assert any(isinstance(e, CitationDelta) for e in events)
    assert check_answer(result, chunks).status == "answered"
    assert result.parts[1].citations[0].cited_text == "Everyone gets 25 days."
    assert (
        check_answer(await complete(provider, request("fake:not-found")), chunks).status
        == "not_found"
    )
    assert check_answer(await complete(provider, request("x", [])), []).status == "not_found"
    assert (
        check_answer(await complete(provider, request("fake:uncited")), chunks).status
        == "partially_supported"
    )
    assert (await complete(provider, request("fake:refuse"))).stop_reason == "refusal"


class StubStream:
    def __init__(self, events, final):
        self.events, self.final = events, final

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        async def gen():
            for event in self.events:
                yield event

        return gen()

    async def get_final_message(self):
        return self.final


class StubClient:
    def __init__(self, stream=None, error=None):
        self.calls = []
        self._stream, self._error = stream, error
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._open))

    def _open(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._stream


def _final_message():
    citation = SimpleNamespace(
        type="char_location",
        document_index=0,
        start_char_index=0,
        end_char_index=23,
        cited_text="Everyone gets 25 days. ",
    )
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text="You get ", citations=None),
            SimpleNamespace(type="text", text="25 days", citations=[citation]),
        ],
        stop_reason="end_turn",
        stop_details=None,
        model="claude-opus-5-5",
        usage=SimpleNamespace(
            input_tokens=900,
            output_tokens=40,
            cache_read_input_tokens=None,
            cache_creation_input_tokens=0,
            iterations=None,
        ),
        _request_id="req_123",
    )


@pytest.mark.anyio
async def test_the_claude_provider_streams_and_parses_the_final_message() -> None:
    events = [
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text="You get "),
        SimpleNamespace(type="citation", citation=_final_message().content[2].citations[0]),
    ]
    provider = AnthropicProvider("claude-opus-5-5")
    provider._client = StubClient(StubStream(events, _final_message()))
    request = LLMRequest("system", [{"role": "user", "content": "q"}], 2000, effort="low")

    received = [event async for event in provider.stream(request)]

    call = provider._client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_config"] == {"effort": "low"}
    assert call["max_tokens"] == 2000 and call["system"] == "system"
    assert call["betas"] == ["server-side-fallback-2026-07-01"] and call["fallbacks"] == "default"
    assert "temperature" not in call
    assert received[0] == TextDelta("You get ")
    assert received[1] == CitationDelta(RawCitation(0, 0, 23, "Everyone gets 25 days. "))
    result = received[-1].result
    assert [p.text for p in result.parts] == ["You get ", "25 days"]
    assert result.usage == Usage(900, 40, 0, 0)
    assert (result.model, result.request_id, result.fallback_used) == (
        "claude-opus-5-5",
        "req_123",
        False,
    )


@pytest.mark.anyio
async def test_claude_errors_become_unavailable_or_configuration_errors() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    request_obj = LLMRequest("s", [{"role": "user", "content": "q"}], 100)
    cases = [
        (anthropic.APITimeoutError(request=request), LLMUnavailableError),
        (
            anthropic.InternalServerError(
                "overloaded", response=httpx2.Response(529, request=request), body=None
            ),
            LLMUnavailableError,
        ),
        (
            anthropic.AuthenticationError(
                "invalid x-api-key", response=httpx2.Response(401, request=request), body=None
            ),
            LLMConfigurationError,
        ),
    ]
    for error, expected in cases:
        provider = AnthropicProvider("claude-opus-5-5", refusal_fallback=False)
        provider._client = StubClient(error=error)
        with pytest.raises(expected):
            await complete(provider, request_obj)
        assert "betas" not in provider._client.calls[0]


@pytest.mark.anyio
async def test_missing_credentials_fail_locally_as_a_configuration_error(monkeypatch) -> None:
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    # A closed local port: even if the SDK tried to send, nothing would leave this machine.
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", "/nonexistent-knowrix-test")
    provider = AnthropicProvider("claude-opus-5-5", max_retries=0, timeout=5)

    with pytest.raises(LLMConfigurationError, match="no Anthropic credentials"):
        await complete(provider, LLMRequest("s", [{"role": "user", "content": "q"}], 100))


def test_chat_requests_are_checked() -> None:
    assert ChatRequest(question="  How many days?  ").question == "How many days?"
    for bad in [{"question": " "}, {"question": "x" * 2001}, {"question": "x", "model": "y"}]:
        with pytest.raises(ValidationError):
            ChatRequest(**bad)
