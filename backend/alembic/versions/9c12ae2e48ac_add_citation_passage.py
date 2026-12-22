"""add citation passage

Phase 13 (TD-084): each citation keeps the sentence(s) around its quote, so the quote can be
shown in context, also after the cited document is deleted. Existing rows get NULL.

Revision ID: 9c12ae2e48ac
Revises: 2b4cc2151ef0
Create Date: 2026-12-21 22:05:27.437174

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9c12ae2e48ac"
down_revision: str | Sequence[str] | None = "2b4cc2151ef0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("citations", sa.Column("passage", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("citations", "passage")
