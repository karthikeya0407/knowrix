"""Request and response shapes for the evaluation endpoints (administrators only)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.chat import MAX_QUESTION_CHARACTERS
from app.schemas.search import MAX_QUERY_CHARACTERS, MAX_TOP_K

MAX_QUESTIONS = 1000
RunMode = Literal["retrieval", "answers"]
RunRetriever = Literal["dense", "sparse", "hybrid", "rerank"]
RunStatus = Literal["queued", "running", "succeeded", "failed"]


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The document's file name; folders before it are ignored.
    file: str = Field(min_length=1, max_length=500)
    # Copied exactly from the document's text (line breaks and spacing may differ). It must
    # occur there once.
    quote: str = Field(min_length=1, max_length=5000)


class GoldenQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100)
    question: str = Field(
        min_length=1, max_length=min(MAX_QUERY_CHARACTERS, MAX_QUESTION_CHARACTERS)
    )
    # false: the documents do not answer it, and the right reply is "not found".
    answerable: bool = True
    evidence: list[EvidenceRequest] = Field(default_factory=list, max_length=50)
    tags: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _evidence_matches_answerable(self) -> "GoldenQuestionRequest":
        if not self.question.strip():
            raise ValueError("question must contain text")
        if any(not e.quote.strip() for e in self.evidence):
            raise ValueError("a quote must contain text")
        if self.answerable and not self.evidence:
            raise ValueError("an answerable question needs evidence")
        if not self.answerable and self.evidence:
            raise ValueError("an unanswerable question has no evidence")
        return self


class DatasetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200, pattern=r"\S")
    description: str | None = Field(default=None, max_length=5000)
    questions: list[GoldenQuestionRequest] = Field(min_length=1, max_length=MAX_QUESTIONS)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> "DatasetCreateRequest":
        ids = [question.id for question in self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("question ids must be unique")
        return self


class DatasetResponse(BaseModel):
    id: uuid.UUID
    name: str
    # 1, 2, 3, ... per name. A version never changes.
    version: int
    description: str | None
    content_hash: str
    questions: int
    unanswerable: int
    created_at: datetime


class DatasetDetailResponse(DatasetResponse):
    items: list[dict[str, Any]]


class DatasetListResponse(BaseModel):
    items: list[DatasetResponse]
    total: int
    limit: int
    offset: int


class RunSettingsRequest(BaseModel):
    """What to change for this run. Leave a field out for the server's setting."""

    model_config = ConfigDict(extra="forbid")

    # Results asked for (retrieval runs: at least 10 to measure Recall@10) or chunks
    # considered for the context (answer runs).
    top_k: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    fusion_method: Literal["rrf", "weighted"] | None = None
    rrf_k: int | None = Field(default=None, ge=0, le=1000)
    hybrid_candidates: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    dense_weight: float | None = Field(default=None, ge=0, le=10)
    sparse_weight: float | None = Field(default=None, ge=0, le=10)
    rerank_enabled: bool | None = None
    rerank_candidates: int | None = Field(default=None, ge=1, le=MAX_TOP_K)
    # Answer runs only.
    context_tokens: int | None = Field(default=None, ge=200, le=50000)
    abstention_enabled: bool | None = None
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None

    @model_validator(mode="after")
    def _some_retriever_counts(self) -> "RunSettingsRequest":
        if self.dense_weight == 0 and self.sparse_weight == 0:
            raise ValueError("at least one weight must be above 0")
        return self


ANSWER_ONLY = ("context_tokens", "abstention_enabled", "effort")


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: uuid.UUID
    mode: RunMode
    label: str | None = Field(default=None, min_length=1, max_length=200)
    # Retrieval runs only; default "rerank" (hybrid search, reranked: what answers use).
    retriever: RunRetriever | None = None
    settings: RunSettingsRequest = Field(default_factory=RunSettingsRequest)
    # Answer runs only: also score faithfulness, answer relevance and citation support with
    # the judge model (one more paid call per answer).
    judge: bool = False
    # Measure only these questions of the dataset (e.g. a first try with a real model).
    question_ids: list[str] | None = Field(default=None, min_length=1, max_length=MAX_QUESTIONS)
    # Required when a paid model is used: the run stops when it has spent this much.
    max_cost_usd: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _options_fit_the_mode(self) -> "RunCreateRequest":
        if self.mode == "answers":
            if self.retriever is not None:
                raise ValueError("retriever can only be chosen in retrieval mode")
            return self
        if self.judge:
            raise ValueError("judge needs answers mode")
        given = [name for name in ANSWER_ONLY if getattr(self.settings, name) is not None]
        if given:
            raise ValueError(f"{', '.join(given)} can only be set in answers mode")
        return self


class RunResponse(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_name: str
    dataset_version: int
    mode: RunMode
    label: str | None
    status: RunStatus
    # true: a stand-in model answered or judged; the numbers say nothing about quality.
    simulated: bool
    questions: int
    questions_done: int
    # Each metric's mean and the number of questions it applies to.
    metrics: dict[str, Any]
    cost_usd: float
    max_cost_usd: float | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class RunDetailResponse(RunResponse):
    config: dict[str, Any]
    corpus: dict[str, Any]


class RunListResponse(BaseModel):
    items: list[RunResponse]
    total: int
    limit: int
    offset: int


class ResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: str
    question: str
    answerable: bool
    tags: list[str]
    metrics: dict[str, float]
    abstained: bool | None
    details: dict[str, Any]
    latency_ms: float | None
    cost_usd: float | None
    error_message: str | None


class ResultListResponse(BaseModel):
    items: list[ResultResponse]
    total: int
    limit: int
    offset: int


class MetricComparisonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    metric: str
    questions: int
    baseline: float
    candidate: float
    difference: float
    # 95% confidence interval of the difference (paired bootstrap).
    ci_low: float
    ci_high: float
    better: int
    worse: int
    same: int
    verdict: Literal["improved", "regressed", "no_clear_change", "too_few_questions"]


class ComparisonResponse(BaseModel):
    baseline: RunResponse
    candidate: RunResponse
    metrics: list[MetricComparisonResponse]
    # Settings that differ, as [baseline, candidate].
    changed_settings: dict[str, list[Any]]
    # Reasons to be careful with this comparison (different documents, stand-in models, ...).
    warnings: list[str]
