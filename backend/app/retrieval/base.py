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

    `rank` starts at 1. `score` is higher for better matches but its scale belongs to the
    retriever: cosine similarity 0–1 for dense search, a BM25 score of 0 or more (no upper
    limit) for sparse search. Compare scores only within one result list (TD-080).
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
    # Hybrid search only: retriever name → {"rank", "score"} where that retriever placed it.
    sources: dict[str, dict[str, float]] | None = None


@dataclass(frozen=True)
class RetrievalResult:
    """The results of one search and how long its steps took."""

    results: list[RetrievedChunk]
    # The embedding model that ranked the results (dense search), else None.
    model: dict[str, Any] | None
    timings_ms: dict[str, float]
    # How keyword results were ranked (sparse search: method and parameters), else None.
    ranking: dict[str, Any] | None = None
    # How results were fused (hybrid search: method and parameters), else None.
    fusion: dict[str, Any] | None = None
    # How results were reranked (model and candidates read), else None.
    reranking: dict[str, Any] | None = None
