"""Accounts and roles."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Role(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A permission level, for example "user" or "administrator"."""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(50), unique=True)
    description: Mapped[str | None] = mapped_column(String(255))

    # passive_deletes="all": deleting a role never touches its users in Python; the
    # database's RESTRICT rule decides (it refuses while users still have the role).
    users: Mapped[list["User"]] = relationship(
        back_populates="role", lazy="raise", passive_deletes="all"
    )


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A person who can log in. The password is only ever stored as a hash."""

    __tablename__ = "users"
    __table_args__ = (
        # Emails are stored in lowercase, so "A@x.com" and "a@x.com" cannot both register.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set by a password change or "sign out everywhere": access tokens issued before it are
    # refused (refresh tokens are revoked at the same time). Empty: never.
    sessions_valid_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # RESTRICT: a role cannot be deleted while users still have it.
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), index=True
    )

    role: Mapped[Role] = relationship(back_populates="users", lazy="raise")
