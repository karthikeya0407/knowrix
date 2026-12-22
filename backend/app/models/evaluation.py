"""Golden datasets, the evaluation runs measured against them, and each question's result."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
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


class EvaluationRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EvaluationMode(StrEnum):
    # Search only: rank metrics (Recall@K, MRR, ...). No language model.
    RETRIEVAL = "retrieval"
    # The whole pipeline, as in POST /chat: context, citation, abstention and judged metrics.
    ANSWERS = "answers"


class EvaluationDataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A versioned set of test questions with their expected sources. Never changed after it
    is created: different questions are a new version."""

    __tablename__ = "evaluation_datasets"
    __table_args__ = (
        UniqueConstraint("name", "version"),
        # The same questions are stored once per name.
        UniqueConstraint("name", "content_hash"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[int]
    description: Mapped[str | None] = mapped_column(Text)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # SHA-256 of the items (app/evaluation/golden.py).
    content_hash: Mapped[str] = mapped_column(String(64))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One measurement of the pipeline (with one configuration) on one dataset."""

    __tablename__ = "evaluation_runs"
    __table_args__ = (CheckConstraint("question_count >= 0", name="question_count_not_negative"),)

    # RESTRICT: a dataset with recorded runs cannot be deleted.
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluation_datasets.id", ondelete="RESTRICT"), index=True
    )
    mode: Mapped[EvaluationMode] = mapped_column(enum_type(EvaluationMode, "evaluation_mode"))
    label: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[EvaluationRunStatus] = mapped_column(
        enum_type(EvaluationRunStatus, "evaluation_run_status"),
        server_default=EvaluationRunStatus.QUEUED.value,
    )
    # The pipeline settings used (chunk size, top-k, model names, ...).
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # The documents searched (file names, text hashes, chunk counts) and their fingerprint.
    corpus: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # The measured results (Recall@5, MRR, faithfulness, ...).
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    question_count: Mapped[int] = mapped_column(server_default=text("0"))
    # True when a stand-in model answered or judged: the numbers only show the code works.
    simulated: Mapped[bool] = mapped_column(server_default=false())
    # Spent on answers and judging (US dollars), and the limit the run was given.
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default=text("0"))
    max_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Since Phase 15: when it was sent to the queue, and the worker's last sign of life.
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class EvaluationResult(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """What one question scored in one run, and why (what was found, answered and cited)."""

    __tablename__ = "evaluation_results"
    __table_args__ = (
        UniqueConstraint("run_id", "question_id"),
        CheckConstraint("position >= 0", name="position_not_negative"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), index=True
    )
    # The question's id in the dataset, and its place there (0, 1, 2, ...).
    question_id: Mapped[str] = mapped_column(String(100))
    position: Mapped[int]
    question: Mapped[str] = mapped_column(Text)
    answerable: Mapped[bool]
    tags: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Only the metrics that apply to this question.
    metrics: Mapped[dict[str, float]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # Copies, not links: a result stays readable after its documents are deleted.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # Whether no answer was given (null in retrieval runs).
    abstained: Mapped[bool | None]
    latency_ms: Mapped[float | None]
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    # Set when the question could not be measured; it then has no metrics.
    error_message: Mapped[str | None] = mapped_column(Text)
