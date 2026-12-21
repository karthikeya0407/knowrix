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


class UsageResponse(BaseModel):
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    question_message_id: uuid.UUID
    message_id: uuid.UUID
    status: AnswerStatus
    answer: str
    segments: list[SegmentResponse]
    citations: list[CitationResponse]
    sources: list[SourceResponse]
    uncertainty: dict[str, Any]
    model: str | None
    stop_reason: str | None
    usage: UsageResponse
    # US dollars, from KNOWRIX_LLM_PRICES; null when the model has no price.
    cost_usd: float | None
    prompt_version: str
    timings_ms: dict[str, float]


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
    citations: list[CitationResponse] = Field(default_factory=list)


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    total: int
    limit: int
    offset: int
