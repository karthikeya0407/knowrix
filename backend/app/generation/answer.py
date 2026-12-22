"""Checking an answer against its sources (TD-083), so nothing unsupported is presented as
verified.

Every citation the model returned is checked again: its document must be one of the context
chunks, its character range must lie inside that chunk, and the chunk's text there must equal
the quoted text. Citations that fail are dropped and counted. Each answer is split into
segments (the model's text blocks); a segment with a valid citation is *supported*. A segment
without one that makes a claim (8 words or more, so connecting phrases such as "According to
your documents," are not counted) is *unsupported* and listed in `uncertainty`.

Status:
- `refused`: the model declined (safety); no answer text is shown as an answer.
- `not_found`: the model said the documents do not answer the question (the fixed sentence in
  the prompt), or nothing was retrieved.
- `unverified`: text without a single valid citation.
- `partially_supported`: some claims are cited, at least one is not.
- `answered`: every claim is cited.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from app.generation.context import ContextChunk
from app.generation.prompts import NOT_FOUND_SENTENCE
from app.generation.providers import LLMResult, RawCitation

AnswerStatus = Literal["answered", "partially_supported", "unverified", "not_found", "refused"]
UNSUPPORTED_MIN_WORDS = 8
# A citation's passage: the quote widened to whole sentences, at most this many characters
# on each side (Phase 13).
PASSAGE_REACH = 300
_SENTENCE_BREAK = re.compile(r"[.!?](?=\s)|\n")


@dataclass(frozen=True)
class AnswerCitation:
    rank: int  # 1, 2, 3, ... in order of first use
    context_number: int  # which context document (1-based)
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    filename: str
    version_number: int
    page_number: int | None
    section: str | None
    quote: str
    # Where the quote is in the cited version's whole text (None if the chunk has no
    # positions), and which part of the answer it supports.
    start_char: int | None
    end_char: int | None
    answer_start: int
    answer_end: int
    passage: str = ""


def passage_around(content: str, start: int, end: int) -> str:
    """The quote at `content[start:end]` widened to the sentences it sits in (sentences end
    at . ! ? followed by a space, or a line break), never more than `PASSAGE_REACH`
    characters beyond the quote on either side."""
    low = max(0, start - PASSAGE_REACH)
    before = [m.end() for m in _SENTENCE_BREAK.finditer(content, low, start)]
    begin = before[-1] if before else low
    if content[start:end].rstrip().endswith((".", "!", "?")):  # the quote ends its sentence
        return " ".join(content[begin:end].split())
    after = _SENTENCE_BREAK.search(content, end, min(len(content), end + PASSAGE_REACH))
    finish = after.end() if after else min(len(content), end + PASSAGE_REACH)
    return " ".join(content[begin:finish].split())


@dataclass(frozen=True)
class Segment:
    text: str
    start: int
    end: int
    citation_ranks: list[int]
    supported: bool
    makes_claim: bool


@dataclass(frozen=True)
class CheckedAnswer:
    text: str
    status: AnswerStatus
    segments: list[Segment]
    citations: list[AnswerCitation]
    uncertainty: dict[str, Any] = field(default_factory=dict)


def _same_text(a: str, b: str) -> bool:
    return " ".join(a.split()) == " ".join(b.split())


def _valid(citation: RawCitation, context: Sequence[ContextChunk]) -> bool:
    if not 0 <= citation.document_index < len(context):
        return False
    content = context[citation.document_index].content
    if not 0 <= citation.start < citation.end <= len(content):
        return False
    return _same_text(content[citation.start : citation.end], citation.cited_text)


def check_answer(result: LLMResult, context: Sequence[ContextChunk]) -> CheckedAnswer:
    if result.stop_reason == "refusal":
        return CheckedAnswer(
            text="",
            status="refused",
            segments=[],
            citations=[],
            uncertainty={"refusal_category": result.refusal_category},
        )

    ranks: dict[tuple[int, int, int], int] = {}
    citations: list[AnswerCitation] = []
    segments: list[Segment] = []
    rejected = 0
    position = 0
    for part in result.parts:
        start, end = position, position + len(part.text)
        position = end
        part_ranks: list[int] = []
        for raw in part.citations:
            if not _valid(raw, context):
                rejected += 1
                continue
            key = (raw.document_index, raw.start, raw.end)
            if key not in ranks:
                ranks[key] = len(ranks) + 1
                chunk = context[raw.document_index]
                offset = chunk.start_char
                citations.append(
                    AnswerCitation(
                        rank=ranks[key],
                        context_number=chunk.number,
                        chunk_id=chunk.chunk_id,
                        document_id=chunk.document_id,
                        document_title=chunk.document_title,
                        filename=chunk.filename,
                        version_number=chunk.version_number,
                        page_number=chunk.page_number,
                        section=chunk.section,
                        quote=raw.cited_text,
                        start_char=None if offset is None else offset + raw.start,
                        end_char=None if offset is None else offset + raw.end,
                        answer_start=start,
                        answer_end=end,
                        passage=passage_around(chunk.content, raw.start, raw.end),
                    )
                )
            if ranks[key] not in part_ranks:
                part_ranks.append(ranks[key])
        segments.append(
            Segment(
                text=part.text,
                start=start,
                end=end,
                citation_ranks=part_ranks,
                supported=bool(part_ranks),
                makes_claim=len(part.text.split()) >= UNSUPPORTED_MIN_WORDS,
            )
        )

    text = "".join(part.text for part in result.parts)
    unsupported = [s.text.strip() for s in segments if s.makes_claim and not s.supported]
    letters = sum(len(s.text.strip()) for s in segments) or 1
    supported_share = sum(len(s.text.strip()) for s in segments if s.supported) / letters
    if text.strip().startswith(NOT_FOUND_SENTENCE):
        status: AnswerStatus = "not_found"
    elif not citations:
        status = "unverified"
    elif unsupported:
        status = "partially_supported"
    else:
        status = "answered"
    notes = []
    if result.stop_reason == "max_tokens":
        notes.append("The answer was cut off at the length limit.")
    if result.fallback_used:
        notes.append(f"Answered by the fallback model {result.model}.")
    return CheckedAnswer(
        text=text,
        status=status,
        segments=segments,
        citations=citations,
        uncertainty={
            "supported_share": round(supported_share, 3),
            "unsupported_segments": [] if status == "not_found" else unsupported,
            "citations_rejected": rejected,
            "truncated": result.stop_reason == "max_tokens",
            "fallback_used": result.fallback_used,
            "notes": notes,
        },
    )
