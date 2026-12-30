"""add user sessions_valid_after

2026-12-30 (KI-108): a password change or "sign out everywhere" records when it happened, and
access tokens issued before it are refused. Optional, so existing rows stay valid.

Revision ID: b7e3c1d9a4f2
Revises: da1f4036589e
Create Date: 2026-12-30 10:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e3c1d9a4f2"
down_revision: str | Sequence[str] | None = "da1f4036589e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users", sa.Column("sessions_valid_after", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "sessions_valid_after")
