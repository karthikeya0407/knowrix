"""A permanent record of security-relevant actions."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class AuditEvent(UUIDPrimaryKeyMixin, Base):
    """Who did what, to what, and when. Rows are only ever added, never changed."""

    __tablename__ = "audit_events"

    # SET NULL: if the user is deleted, the event stays but no longer points to them.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # What happened, for example "auth.login_failed" or "document.deleted".
    action: Mapped[str] = mapped_column(String(100), index=True)
    target_type: Mapped[str | None] = mapped_column(String(50))
    target_id: Mapped[uuid.UUID | None]
    # Links the event to the request's log lines (the X-Request-ID).
    request_id: Mapped[str | None] = mapped_column(String(64))
    # Extra facts about the event. Never put passwords, tokens or document text here.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
