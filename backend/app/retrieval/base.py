"""The shapes every retriever shares: what to search, and what a result looks like."""

import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SearchFilters:
    """Limits on which chunks may be returned. `None` means "no limit"."""

    document_ids: tuple[uuid.UUID, ...] | None = None
    content_types: tuple[str, ...] | None = None


@dataclass(frozen=True)
class RetrievedChunk:
    """One search result: the chunk, where it comes from, and how well it matches.

    `score` is normalised to 0–1 for every retriever, higher is better; `rank` starts at 1.
    """

    rank: int
    score: float
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    filename: str
    content_type: str
    version_number: int
    chunk_index: int
    content: str
    token_count: int
    page_number: int | None
    start_char: int | None
    end_char: int | None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievalResult:
    """The results of one search and how long its steps took."""

    results: list[RetrievedChunk]
    model: dict[str, Any]
    timings_ms: dict[str, float]
