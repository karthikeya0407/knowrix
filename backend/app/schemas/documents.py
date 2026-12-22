"""Request and response shapes for the document endpoints. Storage locations are never shown."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.chunking.config import (
    DEFAULT_CHUNK_OVERLAP_TOKENS,
    DEFAULT_CHUNK_SIZE_TOKENS,
    DEFAULT_METADATA_AWARE,
    DEFAULT_STRATEGY,
    MAX_CHUNK_SIZE_TOKENS,
    MIN_CHUNK_SIZE_TOKENS,
    ChunkingConfig,
    ChunkingStrategy,
)
from app.models import BlockKind, DocumentStatus, JobStatus, JobType


class DocumentVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    # SHA-256 of the file: lets a client check that its upload arrived unchanged.
    content_hash: str
    file_size_bytes: int
    # Filled in once the version's text has been read; None before that, and for non-PDFs.
    page_count: int | None
    created_at: datetime


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    original_filename: str
    content_type: str
    status: DocumentStatus
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentResponse):
    versions: list[DocumentVersionResponse]

    @field_validator("versions")
    @classmethod
    def _oldest_first(
        cls, versions: list[DocumentVersionResponse]
    ) -> list[DocumentVersionResponse]:
        return sorted(versions, key=lambda version: version.version_number)


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    # How many documents there are in total, so a client can show page numbers.
    total: int
    limit: int
    offset: int


class ProcessingJobResponse(BaseModel):
    """One background job of the document's newest version (Phase 15)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    # ingestion: read and chunk the text; embedding: make the vectors.
    job_type: JobType
    # queued, running, succeeded or failed. Queued with `next_attempt_at`: waiting to be
    # tried again after a temporary failure.
    status: JobStatus
    attempts: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    next_attempt_at: datetime | None


class DocumentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: DocumentStatus
    updated_at: datetime
    # Why processing failed, e.g. "The PDF is password-protected. ...". None unless failed.
    processing_error: str | None
    # The newest version's jobs, oldest first.
    jobs: list[ProcessingJobResponse] = []


class DocumentBlockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    block_index: int
    kind: BlockKind
    text: str
    page_number: int | None
    # The heading this block belongs to, if the document has headings.
    section: str | None
    # Where the block is in the version's whole text (blocks joined by a blank line).
    start_char: int
    end_char: int


class DocumentContentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    version_number: int
    page_count: int | None
    # What was found while reading: title, author, word count, pages without text, ...
    metadata: dict[str, Any]
    blocks: list[DocumentBlockResponse]
    total: int
    limit: int
    offset: int


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_index: int
    content: str
    token_count: int
    # The page the chunk starts on (PDFs only).
    page_number: int | None
    # Where the chunk is in the version's whole text, like the blocks' positions.
    start_char: int | None
    end_char: int | None
    # section, pages and block_kinds.
    metadata: dict[str, Any] = Field(validation_alias=AliasChoices("chunk_metadata", "metadata"))


class DocumentChunksResponse(BaseModel):
    document_id: uuid.UUID
    version_number: int
    # How the chunks were made (strategy, sizes, token counter). None if the version was
    # processed before chunking existed: process it again to get chunks.
    chunking: dict[str, Any] | None
    chunks: list[ChunkResponse]
    total: int
    limit: int
    offset: int


class EmbeddingModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    version: str
    dimensions: int
    # How many of the version's chunks have a vector from this model version.
    count: int


class DocumentEmbeddingsResponse(BaseModel):
    document_id: uuid.UUID
    version_number: int
    # The model new documents are embedded with now: {"model", "version", "dimensions"}.
    current_model: dict[str, Any]
    chunk_count: int
    # Chunks with a vector from the current model. Search uses only those.
    embedded_count: int
    # True when every chunk has a vector from the current model.
    complete: bool
    # What the last processing run recorded: model, chunks embedded, chunks cut off because
    # they were longer than the model's input limit. None if processed before embeddings.
    embedding: dict[str, Any] | None
    models: list[EmbeddingModelResponse]


class ChunkPreviewRequest(BaseModel):
    """Chunking settings to try. Leave a value out to use its default."""

    strategy: ChunkingStrategy = DEFAULT_STRATEGY
    chunk_size_tokens: int = Field(
        default=DEFAULT_CHUNK_SIZE_TOKENS, ge=MIN_CHUNK_SIZE_TOKENS, le=MAX_CHUNK_SIZE_TOKENS
    )
    chunk_overlap_tokens: int = Field(default=DEFAULT_CHUNK_OVERLAP_TOKENS, ge=0)
    metadata_aware: bool = DEFAULT_METADATA_AWARE

    @model_validator(mode="after")
    def _overlap_is_smaller_than_a_chunk(self) -> "ChunkPreviewRequest":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be smaller than chunk_size_tokens")
        return self

    def to_config(self) -> ChunkingConfig:
        return ChunkingConfig(
            strategy=self.strategy,
            chunk_size_tokens=self.chunk_size_tokens,
            chunk_overlap_tokens=self.chunk_overlap_tokens,
            metadata_aware=self.metadata_aware,
        )


class ChunkMetricsResponse(BaseModel):
    """What the chunks look like. Search quality is measured later, with retrieval."""

    model_config = ConfigDict(from_attributes=True)

    chunk_count: int
    tokens_min: int
    tokens_mean: float
    tokens_median: float
    tokens_p95: int
    tokens_max: int
    over_limit: int
    small_share: float
    sentence_end_share: float
    tables_split: int
    section_crossings: int
    overlap_ratio: float
    coverage: float


class ChunkPreviewResponse(BaseModel):
    document_id: uuid.UUID
    version_number: int
    chunking: dict[str, Any]
    metrics: ChunkMetricsResponse
    chunks: list[ChunkResponse]
    total: int
    limit: int
    offset: int
