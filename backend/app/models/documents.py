"""Documents, their versions, extracted text blocks, processing jobs, chunks and embeddings."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    enum_type,
)


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class JobType(StrEnum):
    INGESTION = "ingestion"
    EMBEDDING = "embedding"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class BlockKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    TABLE = "table"


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One uploaded document, owned by one user. Its content lives in its versions."""

    __tablename__ = "documents"

    # CASCADE: deleting a user deletes their documents.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    status: Mapped[DocumentStatus] = mapped_column(
        enum_type(DocumentStatus, "document_status"),
        server_default=DocumentStatus.UPLOADED.value,
    )

    # passive_deletes="all": the database's CASCADE rule deletes the versions.
    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document", lazy="raise", passive_deletes="all"
    )


class DocumentVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One uploaded file for a document. A new upload of the same document is a new version."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number"),
        # The same file content cannot be stored twice for one document.
        UniqueConstraint("document_id", "content_hash"),
        CheckConstraint("version_number >= 1", name="version_number_positive"),
        CheckConstraint("file_size_bytes >= 0", name="file_size_not_negative"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int]
    # SHA-256 of the file, as 64 hexadecimal characters.
    content_hash: Mapped[str] = mapped_column(String(64))
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    storage_path: Mapped[str] = mapped_column(String(500))
    page_count: Mapped[int | None]
    # Filled in by ingestion: SHA-256 of the cleaned text, to find the same content uploaded
    # as a different file, and what was learned about the file (title, author, counts, ...).
    text_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    extracted_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )

    document: Mapped[Document] = relationship(back_populates="versions", lazy="raise")


class ProcessingJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A background task for one document version, such as parsing or embedding it."""

    __tablename__ = "processing_jobs"
    __table_args__ = (CheckConstraint("attempts >= 0", name="attempts_not_negative"),)

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    job_type: Mapped[JobType] = mapped_column(enum_type(JobType, "job_type"))
    status: Mapped[JobStatus] = mapped_column(
        enum_type(JobStatus, "job_status"),
        server_default=JobStatus.QUEUED.value,
        index=True,
    )
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Since Phase 15 (TD-086): why it failed, as a code (`invalid_file`, `embedding_failed`,
    # ...); when it was last sent to the queue, and when it may start again after a temporary
    # failure; the running worker's last sign of life; and when it was given up on after its
    # last try (dead letter).
    error_code: Mapped[str | None] = mapped_column(String(50))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dead_lettered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class DocumentBlock(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One piece of cleaned text from a document version: a heading, a paragraph or a table.

    Together, in `block_index` order, the blocks are the version's whole text. Each block
    remembers where it came from (page, section, position), so later answers can cite it.
    """

    __tablename__ = "document_blocks"
    __table_args__ = (
        UniqueConstraint("document_version_id", "block_index"),
        CheckConstraint("block_index >= 0", name="block_index_not_negative"),
        CheckConstraint("start_char >= 0 AND end_char >= start_char", name="char_range_valid"),
    )

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    # Position of the block inside its version: 0, 1, 2, ...
    block_index: Mapped[int]
    kind: Mapped[BlockKind] = mapped_column(enum_type(BlockKind, "block_kind"))
    text: Mapped[str] = mapped_column(Text)
    # The page it came from (PDF only) and the nearest heading above it, if any.
    page_number: Mapped[int | None]
    section: Mapped[str | None] = mapped_column(String(500))
    # Where the block sits in the version's whole text (the blocks joined by blank lines).
    start_char: Mapped[int]
    end_char: Mapped[int]


class Chunk(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A small piece of a document version: the unit that search finds and answers cite."""

    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_version_id", "chunk_index"),
        CheckConstraint("chunk_index >= 0", name="chunk_index_not_negative"),
        # Keyword search: finds the chunks containing a word (Phase 9, TD-079).
        Index("ix_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )

    document_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    # Position of the chunk inside its document version: 0, 1, 2, ...
    chunk_index: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]
    page_number: Mapped[int | None]
    start_char: Mapped[int | None]
    end_char: Mapped[int | None]
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    # The chunk's searchable words, computed by PostgreSQL from `content` with
    # knowrix_search_vector() (app/retrieval/text_search.py). Never written by the app, and
    # not loaded with the chunk unless asked for.
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("knowrix_search_vector(content)", persisted=True), deferred=True
    )


class Embedding(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The vector for one chunk, made by one specific embedding model."""

    __tablename__ = "embeddings"
    __table_args__ = (
        UniqueConstraint("chunk_id", "model_name", "model_version"),
        # The stored vector must have exactly the number of dimensions the model produces.
        CheckConstraint("vector_dims(embedding) = dimensions", name="dimensions_match"),
        # Counting and finding vectors per model version (status, backfill, pruning).
        Index("ix_embeddings_model", "model_name", "model_version"),
    )

    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), index=True
    )
    model_name: Mapped[str] = mapped_column(String(200))
    model_version: Mapped[str] = mapped_column(String(100))
    dimensions: Mapped[int]
    # Any size: models make vectors of different sizes. Each model has its own HNSW index,
    # created by a migration (app/embeddings/indexing.py), which casts to that model's size.
    embedding: Mapped[list[float]] = mapped_column(Vector())
