"""Request and response shapes for the search endpoints."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.files import DOCX, HTML, MARKDOWN, PDF, TEXT

MAX_QUERY_CHARACTERS = 1000
MAX_TOP_K = 50
MAX_FILTER_DOCUMENTS = 100

ContentType = Literal[PDF, DOCX, TEXT, MARKDOWN, HTML]  # type: ignore[valid-type]
# dense: by meaning (embeddings, Phase 8). sparse: by words (BM25 keyword search, Phase 9).
Retriever = Literal["dense", "sparse"]


class SearchFiltersRequest(BaseModel):
    """Search only some documents. Leave a filter out to search everything you may see."""

    model_config = ConfigDict(extra="forbid")

    document_ids: list[uuid.UUID] | None = Field(
        default=None, min_length=1, max_length=MAX_FILTER_DOCUMENTS
    )
    content_types: list[ContentType] | None = Field(default=None, min_length=1, max_length=5)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARACTERS)
    retriever: Retriever = "dense"
    # How many results at most; empty = the server's default (KNOWRIX_SEARCH_DEFAULT_TOP_K).
    top_k: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    # Dense search only: leave out results scoring lower than this (cosine similarity, 0–1).
    min_score: float | None = Field(default=None, ge=0, le=1)
    filters: SearchFiltersRequest | None = None

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("query must contain text")
        return value

    @model_validator(mode="after")
    def _min_score_is_for_dense_search(self) -> "SearchRequest":
        # BM25 scores have no fixed scale, so a threshold would mean something different for
        # every question (TD-080).
        if self.min_score is not None and self.retriever != "dense":
            raise ValueError("min_score can only be used with the dense retriever")
        return self


class SearchResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rank: int
    # Higher is better. Dense: cosine similarity, 0–1. Sparse: BM25 score, 0 or more.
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
    metadata: dict[str, Any]


class SearchResponse(BaseModel):
    retriever: Retriever
    # Dense search: the embedding model (name, version, dimensions). Sparse: null.
    model: dict[str, Any] | None
    # Sparse search: the ranking method and its parameters. Dense: null.
    ranking: dict[str, Any] | None = None
    top_k: int
    results: list[SearchResultResponse]
    timings_ms: dict[str, float]
