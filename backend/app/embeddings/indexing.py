"""Vector indexes: one per embedding model, so each model's vectors are found quickly.

The `embeddings` table holds vectors of any size, because different models make vectors of
different sizes. An HNSW index needs one fixed size, so each model gets a *partial expression*
index: it covers only that model's rows, with the vector cast to that model's size. A search
must use exactly the same expression (`vector_expression`) and model condition for PostgreSQL
to use the index.

Adding a model = one Alembic migration that runs `create_index_sql` for it (see TD-071).
"""

import re

from pgvector.sqlalchemy import Vector
from sqlalchemy import ColumnElement, cast

from app.models import Embedding

# HNSW settings (pgvector's defaults): links per node, and the candidate list while building.
HNSW_M = 16
HNSW_EF_CONSTRUCTION = 64


def index_name(model_name: str) -> str:
    """e.g. "BAAI/bge-small-en-v1.5" -> "ix_embeddings_hnsw_baai_bge_small_en_v1_5"."""
    slug = re.sub(r"[^a-z0-9]+", "_", model_name.lower()).strip("_")
    name = f"ix_embeddings_hnsw_{slug}"
    # PostgreSQL cuts names longer than 63 bytes, which could make two names collide.
    if len(name) > 63:
        raise ValueError(f"index name for {model_name!r} is too long: {name}")
    return name


def create_index_sql(model_name: str, dimensions: int) -> str:
    if not 1 <= dimensions <= 2000:
        raise ValueError("HNSW indexes support 1 to 2000 dimensions")
    literal = model_name.replace("'", "''")
    return (
        f"CREATE INDEX {index_name(model_name)} ON embeddings "
        f"USING hnsw ((embedding::vector({dimensions})) vector_cosine_ops) "
        f"WITH (m = {HNSW_M}, ef_construction = {HNSW_EF_CONSTRUCTION}) "
        f"WHERE model_name = '{literal}'"
    )


def drop_index_sql(model_name: str) -> str:
    return f"DROP INDEX IF EXISTS {index_name(model_name)}"


def vector_expression(dimensions: int) -> ColumnElement:
    """The stored vector as a fixed-size vector, the same expression the index is built on."""
    return cast(Embedding.embedding, Vector(dimensions))
