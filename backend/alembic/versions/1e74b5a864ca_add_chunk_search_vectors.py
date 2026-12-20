"""add chunk search vectors

Backend Phase 9: keyword (sparse) search. Two SQL functions turn text into searchable words
(`knowrix_identifiers`, `knowrix_search_vector`; see app/retrieval/text_search.py), a stored
generated column `chunks.search_vector` keeps every chunk's words (computed by PostgreSQL on
insert, and here for the chunks that already exist), and a GIN index finds the chunks that
contain a word. The SQL is written out here instead of imported, so this migration never
changes; a test checks that it matches app/retrieval/text_search.py.

Revision ID: 1e74b5a864ca
Revises: 72fe9ed984fc
Create Date: 2026-12-20 21:19:26.415108

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1e74b5a864ca"
down_revision: str | Sequence[str] | None = "72fe9ed984fc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CREATE_IDENTIFIERS_FUNCTION = """\
CREATE FUNCTION knowrix_identifiers(content text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
BEGIN ATOMIC
  SELECT coalesce(string_agg(lower(regexp_replace(m[1], '[^A-Za-z0-9]', '', 'g')), ' '), '')
  FROM regexp_matches(content, '([A-Za-z0-9]+(?:[_./:-][A-Za-z0-9]+)+)', 'g') AS m;
END"""

CREATE_SEARCH_VECTOR_FUNCTION = """\
CREATE FUNCTION knowrix_search_vector(content text) RETURNS tsvector
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
RETURN to_tsvector('english'::regconfig, content)
    || to_tsvector('simple'::regconfig, knowrix_identifiers(content))"""


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(CREATE_IDENTIFIERS_FUNCTION)
    op.execute(CREATE_SEARCH_VECTOR_FUNCTION)
    op.execute(
        "ALTER TABLE chunks ADD COLUMN search_vector tsvector "
        "GENERATED ALWAYS AS (knowrix_search_vector(content)) STORED"
    )
    op.create_index("ix_chunks_search_vector", "chunks", ["search_vector"], postgresql_using="gin")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_chunks_search_vector", table_name="chunks", postgresql_using="gin")
    op.drop_column("chunks", "search_vector")
    op.execute("DROP FUNCTION knowrix_search_vector(text)")
    op.execute("DROP FUNCTION knowrix_identifiers(text)")
