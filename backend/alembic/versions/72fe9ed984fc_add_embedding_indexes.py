"""add embedding indexes

Backend Phase 7: an index to count and find vectors per model version, and the HNSW vector
index for the default embedding model, BAAI/bge-small-en-v1.5 (384 dimensions).

The HNSW index is a partial expression index: it covers only that model's rows, with the
vector cast to 384 dimensions (the `embeddings` column holds vectors of any size). The SQL is
written out here instead of imported, so this migration never changes; a test checks that it
matches `app.embeddings.indexing.create_index_sql`. Another model gets its own migration.

Revision ID: 72fe9ed984fc
Revises: 5ae1e4bc35c6
Create Date: 2026-12-20 17:00:17.684715

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "72fe9ed984fc"
down_revision: str | Sequence[str] | None = "5ae1e4bc35c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BGE_SMALL_INDEX = (
    "CREATE INDEX ix_embeddings_hnsw_baai_bge_small_en_v1_5 ON embeddings "
    "USING hnsw ((embedding::vector(384)) vector_cosine_ops) "
    "WITH (m = 16, ef_construction = 64) "
    "WHERE model_name = 'BAAI/bge-small-en-v1.5'"
)


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_embeddings_model", "embeddings", ["model_name", "model_version"], unique=False
    )
    op.execute(BGE_SMALL_INDEX)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP INDEX IF EXISTS ix_embeddings_hnsw_baai_bge_small_en_v1_5")
    op.drop_index("ix_embeddings_model", table_name="embeddings")
