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
FusionMethod = Literal["rrf", "weighted"]


def _clean_query(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("query must contain text")
    return value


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
        return _clean_query(value)

    @model_validator(mode="after")
    def _min_score_is_for_dense_search(self) -> "SearchRequest":
        # BM25 scores have no fixed scale, so a threshold would mean something different for
        # every question (TD-080).
        if self.min_score is not None and self.retriever != "dense":
            raise ValueError("min_score can only be used with the dense retriever")
        return self


class FusionRequest(BaseModel):
    """How to fuse dense and sparse results. Leave a field out for the server's default
    (`KNOWRIX_SEARCH_HYBRID_*`, `KNOWRIX_SEARCH_RRF_K`)."""

    model_config = ConfigDict(extra="forbid")

    # rrf: by rank (no common score scale needed). weighted: min-max normalised scores.
    method: FusionMethod | None = None
    # RRF only: score = weight / (rrf_k + rank). Larger = first places count less.
    rrf_k: int | None = Field(default=None, ge=0, le=1000)
    # Chunks each retriever contributes before fusion (at least top_k are always used).
    candidates: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    dense_weight: float | None = Field(default=None, ge=0, le=10)
    sparse_weight: float | None = Field(default=None, ge=0, le=10)

    @model_validator(mode="after")
    def _something_counts(self) -> "FusionRequest":
        if self.dense_weight == 0 and self.sparse_weight == 0:
            raise ValueError("at least one weight must be above 0")
        return self


class HybridSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARACTERS)
    top_k: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    filters: SearchFiltersRequest | None = None
    fusion: FusionRequest | None = None

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        return _clean_query(value)


class RerankRequest(BaseModel):
    """Reranking options. Leave a field out for the server's default (`KNOWRIX_RERANK_*`)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    # Fused candidates the reranker reads (at least top_k are always used).
    candidates: int | None = Field(default=None, ge=1, le=MAX_TOP_K)


class RetrieveRequest(BaseModel):
    """The retrieval step answers use: hybrid search, then reranking."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARACTERS)
    top_k: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    filters: SearchFiltersRequest | None = None
    fusion: FusionRequest | None = None
    rerank: RerankRequest | None = None

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        return _clean_query(value)


class SourceResponse(BaseModel):
    """Where one retriever placed a hybrid result, with that retriever's own score."""

    rank: int
    score: float


class SearchResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rank: int
    # Higher is better. Dense: cosine similarity, 0–1. Sparse: BM25 score, 0 or more.
    # Hybrid: the fused score (RRF: Σ weight / (k + rank); weighted: 0 to the sum of weights).
    # Retrieve with reranking: the reranker's relevance score (model-specific, may be < 0).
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
    # Hybrid and retrieve: "dense" / "sparse" (and "hybrid" after reranking) → where that
    # step placed this chunk.
    sources: dict[str, SourceResponse] | None = None


class SearchResponse(BaseModel):
    retriever: Literal["dense", "sparse", "hybrid"]
    # Dense search: the embedding model (name, version, dimensions). Sparse: null.
    model: dict[str, Any] | None
    # Sparse search: the ranking method and its parameters. Dense: null.
    ranking: dict[str, Any] | None = None
    # Hybrid search: the fusion method and its parameters. Otherwise null.
    fusion: dict[str, Any] | None = None
    # Retrieve with reranking: the reranking model and how many candidates it read.
    reranking: dict[str, Any] | None = None
    top_k: int
    results: list[SearchResultResponse]
    timings_ms: dict[str, float]
    # True when the result came from the cache (the same search over unchanged documents
    # was done recently; Phase 16). `timings_ms` then has only `cache` and `total`.
    cached: bool = False
