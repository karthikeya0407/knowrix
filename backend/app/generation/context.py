"""Choosing which retrieved chunks the model reads (TD-083): selection, deduplication,
ordering and a token budget.

- **Deduplication:** the same chunk is used once; a chunk that overlaps an already chosen
  chunk of the same document version by more than half of the shorter one is skipped (chunk
  overlap repeats text, TD-061).
- **Ordering:** best first, in the reranker's order: the most relevant evidence comes first.
- **Token budget:** chunks are added while the approximate token count stays within the
  budget; a chunk that does not fit is skipped and smaller later ones may still fit. The
  approximate counter errs on the safe side (KNOWN_ISSUES KI-034).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.chunking.tokens import TokenCounter
from app.retrieval.base import RetrievedChunk

MIN_OVERLAP_SHARE = 0.5


@dataclass(frozen=True)
class ContextChunk:
    """One chunk given to the model as a document, with what is needed to cite it."""

    number: int  # 1, 2, 3, ... in the prompt; the document index is number - 1
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    filename: str
    version_number: int
    content: str
    token_count: int
    start_char: int | None
    end_char: int | None
    page_number: int | None
    section: str | None
    retrieval_rank: int
    retrieval_score: float
    metadata: dict[str, Any] = field(default_factory=dict)
    # When this version of the document was uploaded (filled in by the chat service; used to
    # tell newer from older sources, TD-084).
    updated_at: datetime | None = None


@dataclass(frozen=True)
class ContextSelection:
    chunks: list[ContextChunk]
    tokens: int
    # Why candidates were left out, for the answer's metadata.
    skipped_duplicates: int
    skipped_for_budget: int


def _overlap(a: RetrievedChunk, b: RetrievedChunk) -> float:
    """Share of the shorter chunk that the two cover together (same document version)."""
    if (a.document_id, a.version_number) != (b.document_id, b.version_number):
        return 0.0
    if None in (a.start_char, a.end_char, b.start_char, b.end_char):
        return 0.0
    shared = min(a.end_char, b.end_char) - max(a.start_char, b.start_char)  # type: ignore[type-var,operator]
    shorter = min(a.end_char - a.start_char, b.end_char - b.start_char)  # type: ignore[operator]
    return shared / shorter if shared > 0 and shorter > 0 else 0.0


def select_context(
    results: Sequence[RetrievedChunk], budget_tokens: int, counter: TokenCounter
) -> ContextSelection:
    chosen: list[RetrievedChunk] = []
    counts: list[int] = []
    seen: set[uuid.UUID] = set()
    duplicates = over_budget = 0
    used = 0
    for result in results:
        if result.chunk_id in seen or any(
            _overlap(result, kept) > MIN_OVERLAP_SHARE for kept in chosen
        ):
            duplicates += 1
            continue
        tokens = counter.count(result.content)
        if used + tokens > budget_tokens:
            over_budget += 1
            continue
        seen.add(result.chunk_id)
        chosen.append(result)
        counts.append(tokens)
        used += tokens
    return ContextSelection(
        chunks=[
            ContextChunk(
                number=number,
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                document_title=item.document_title,
                filename=item.filename,
                version_number=item.version_number,
                content=item.content,
                token_count=tokens,
                start_char=item.start_char,
                end_char=item.end_char,
                page_number=item.page_number,
                section=(item.metadata or {}).get("section"),
                retrieval_rank=item.rank,
                retrieval_score=item.score,
                metadata=dict(item.metadata or {}),
            )
            for number, (item, tokens) in enumerate(zip(chosen, counts, strict=True), start=1)
        ],
        tokens=used,
        skipped_duplicates=duplicates,
        skipped_for_budget=over_budget,
    )
