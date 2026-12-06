"""Golden datasets and the evaluation runs measured against them."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_type


class EvaluationRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EvaluationDataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A versioned set of test questions with their expected answers and sources."""

    __tablename__ = "evaluation_datasets"
    __table_args__ = (
        UniqueConstraint("name", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[int]
    description: Mapped[str | None] = mapped_column(Text)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One measurement of the pipeline (with one configuration) on one dataset."""

    __tablename__ = "evaluation_runs"

    # RESTRICT: a dataset with recorded runs cannot be deleted.
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluation_datasets.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[EvaluationRunStatus] = mapped_column(
        enum_type(EvaluationRunStatus, "evaluation_run_status"),
        server_default=EvaluationRunStatus.QUEUED.value,
    )
    # The pipeline settings used (chunk size, top-k, model names, ...).
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # The measured results (Recall@5, MRR, faithfulness, ...).
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
