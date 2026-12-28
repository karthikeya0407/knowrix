"""Conversations, their messages, and the citations behind each answer."""

import uuid
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    enum_type,
)


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A chat session between one user and Knowrix."""

    __tablename__ = "conversations"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(255))


class Message(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One question from the user or one answer from Knowrix."""

    __tablename__ = "messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MessageRole] = mapped_column(enum_type(MessageRole, "message_role"))
    content: Mapped[str] = mapped_column(Text)
    # Filled in for answers only: which model answered, and what it cost.
    model_name: Mapped[str | None] = mapped_column(String(200))
    prompt_tokens: Mapped[int | None]
    completion_tokens: Mapped[int | None]
    latency_ms: Mapped[float | None]
    # True when Knowrix declined to answer because the evidence was too weak.
    abstained: Mapped[bool] = mapped_column(server_default=false())
    # Since Phase 12 (answers only): prompt-cache tokens, the answer's cost in US dollars
    # (from KNOWRIX_LLM_PRICES at the time), why generation stopped, and how the answer was
    # made (status, sources, uncertainty, prompt version, retrieval settings, timings).
    cache_read_tokens: Mapped[int | None]
    cache_write_tokens: Mapped[int | None]
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    stop_reason: Mapped[str | None] = mapped_column(String(40))
    generation_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )


class Citation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Links an answer to a chunk that supports it."""

    __tablename__ = "citations"
    __table_args__ = (
        UniqueConstraint("message_id", "rank"),
        CheckConstraint("rank >= 1", name="rank_positive"),
    )

    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    # SET NULL: if the source chunk is deleted, the citation keeps its quote.
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="SET NULL"), index=True
    )
    # Order of the citation in the answer: 1, 2, 3, ...
    rank: Mapped[int]
    quote: Mapped[str] = mapped_column(Text)
    # Since Phase 12: where the quote is in the cited version's text, and which part of the
    # answer it supports (character positions, end exclusive).
    start_char: Mapped[int | None]
    end_char: Mapped[int | None]
    answer_start: Mapped[int | None]
    answer_end: Mapped[int | None]
    # Since Phase 13: the sentence(s) around the quote in the cited chunk, kept so the quote
    # can be shown in context even after the document is deleted.
    passage: Mapped[str | None] = mapped_column(Text)
