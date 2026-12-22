"""Request and response shapes for the chat endpoints (answers with citations)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.search import SearchFiltersRequest

MAX_QUESTION_CHARACTERS = 2000

AnswerStatus = Literal["answered", "partially_supported", "unverified", "not_found", "refused"]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARACTERS)
    # Continue an earlier conversation (yours only); leave out to start a new one.
    conversation_id: uuid.UUID | None = None
    # Limit which documents can be used, as in search.
    filters: SearchFiltersRequest | None = None
    # true: Server-Sent Events (text as it is written); false: one JSON response.
    stream: bool = False

    @field_validator("question")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must contain text")
        return value


class SegmentResponse(BaseModel):
    text: str
    start: int
    end: int
    # Ranks of the citations that support this part of the answer.
    citations: list[int]
    supported: bool


class CitationResponse(BaseModel):
    rank: int
    chunk_id: uuid.UUID | None
    document_id: uuid.UUID | None
    document_title: str | None
    filename: str | None
    version_number: int | None
    page_number: int | None
    section: str | None
    quote: str
    # Where the quote is in the cited version's text (GET /documents/{id}/content).
    start_char: int | None
    end_char: int | None
    # Which part of the answer it supports.
    answer_start: int | None
    answer_end: int | None
    # The sentence(s) around the quote in the cited chunk (Phase 13), to show it in context.
    passage: str | None = None
    # current: the cited version is still the document's newest. superseded: a newer version
    # was uploaded since (the answer may be out of date). deleted: the document was deleted.
    source_status: Literal["current", "superseded", "deleted"] = "current"


class SourceResponse(BaseModel):
    """A chunk the model was given, whether or not it was cited."""

    number: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    filename: str
    version_number: int
    page_number: int | None
    section: str | None
    retrieval_rank: int
    retrieval_score: float
    cited: bool
    # When this version was uploaded, and whether that is longer ago than
    # KNOWRIX_CHAT_STALE_AFTER_DAYS (possibly out of date).
    uploaded_at: datetime | None = None
    stale: bool = False


class EvidenceResponse(BaseModel):
    """How strong the retrieved evidence was, measured before the model was asked (TD-084)."""

    # none, insufficient, weak, sufficient, or unmeasured (no cut-offs for the reranker).
    level: Literal["none", "insufficient", "weak", "sufficient", "unmeasured"]
    # The reranking model's score of the best chunk, and the model.
    top_score: float | None
    scorer: str | None
    thresholds: dict[str, float] | None
    # Share of the question's content words found in the context, and those not found.
    term_coverage: float
    missing_terms: list[str]
    # Question words that appear in none of your documents (looked up when evidence is weak).
    unknown_terms: list[str]


class AbstentionResponse(BaseModel):
    """Why no answer was given."""

    reason: Literal[
        "no_results",
        "low_relevance",
        "unknown_terms",
        "model_not_found",
        "no_valid_citations",
        "refused",
    ]
    detail: str


class ConflictSideResponse(BaseModel):
    source: int  # the source's number
    document_id: uuid.UUID
    document_title: str
    sentence: str
    uploaded_at: datetime | None


class ConflictResponse(BaseModel):
    """Two sources that may disagree (found by comparing their sentences, not by the model)."""

    kind: Literal["different_values", "negation"]
    first: ConflictSideResponse
    second: ConflictSideResponse
    # The number of the more recently uploaded source, or null if unknown or the same.
    newer_source: int | None


class UsageResponse(BaseModel):
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


class ChatResponse(BaseModel):
    # (Phase 16) True when the answer was replayed from the cache: the same question with the
    # same passages was answered recently; nothing was spent (`cost_usd` 0).
    conversation_id: uuid.UUID
    question_message_id: uuid.UUID
    message_id: uuid.UUID
    status: AnswerStatus
    answer: str
    segments: list[SegmentResponse]
    citations: list[CitationResponse]
    sources: list[SourceResponse]
    uncertainty: dict[str, Any]
    # Phase 13: the evidence check, why no answer was given (null when one was), and sources
    # that may disagree.
    evidence: EvidenceResponse
    abstention: AbstentionResponse | None
    conflicts: list[ConflictResponse]
    model: str | None
    stop_reason: str | None
    usage: UsageResponse
    # US dollars, from KNOWRIX_LLM_PRICES; null when the model has no price.
    cost_usd: float | None
    prompt_version: str
    timings_ms: dict[str, float]
    answer_cached: bool = False


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationResponse):
    message_count: int


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    total: int
    limit: int
    offset: int


class MessageResponse(BaseModel):
    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    # Answers only.
    status: AnswerStatus | None = None
    model: str | None = None
    usage: UsageResponse | None = None
    cost_usd: float | None = None
    abstention: AbstentionResponse | None = None
    citations: list[CitationResponse] = Field(default_factory=list)


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    total: int
    limit: int
    offset: int
