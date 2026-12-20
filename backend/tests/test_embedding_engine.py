"""The embedding package without a database: validation, the stand-in model, index names,
the factory, and (if it is already downloaded) the real default model."""

import importlib.util
import math
import re
from pathlib import Path

import pytest

from app.core.config import Settings
from app.embeddings.base import ChunkingEmbedder, EmbeddingError, EmbeddingSpec
from app.embeddings.factory import create_embedding_model
from app.embeddings.fastembed_model import FastEmbedModel
from app.embeddings.hashing import HashingEmbeddingModel
from app.embeddings.indexing import create_index_sql, drop_index_sql, index_name
from app.embeddings.validation import in_batches, validate_vectors

BACKEND = Path(__file__).resolve().parents[1]
MODEL_CACHE = BACKEND / ".models"
DEFAULT_MODEL_DOWNLOADED = (MODEL_CACHE / "models--Qdrant--bge-small-en-v1.5-onnx-Q").is_dir()


# --- validation ---------------------------------------------------------------------------


def test_vectors_are_scaled_to_length_one() -> None:
    [vector] = validate_vectors([[3.0, 4.0]], expected_count=1, dimensions=2)

    assert vector == pytest.approx([0.6, 0.8])


@pytest.mark.parametrize(
    ("vectors", "count", "dimensions", "problem"),
    [
        ([[1.0, 0.0]], 2, 2, "expected 2 vectors, got 1"),
        ([[1.0, 0.0, 0.0]], 1, 2, "3 dimensions instead of 2"),
        ([[1.0, math.nan]], 1, 2, "NaN or infinity"),
        ([[math.inf, 1.0]], 1, 2, "NaN or infinity"),
        ([[0.0, 0.0]], 1, 2, "all zeros"),
    ],
)
def test_unusable_vectors_are_refused(
    vectors: list[list[float]], count: int, dimensions: int, problem: str
) -> None:
    with pytest.raises(EmbeddingError, match=re.escape(problem)):
        validate_vectors(vectors, count, dimensions)


def test_items_are_split_into_batches_in_order() -> None:
    assert in_batches([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    assert in_batches([], 3) == []
    with pytest.raises(ValueError, match="at least 1"):
        in_batches([1], 0)


# --- the stand-in model -------------------------------------------------------------------


def test_stand_in_model_is_repeatable_and_has_its_own_spec() -> None:
    model = HashingEmbeddingModel(dimensions=64)
    first = model.embed_documents(["Holidays need two weeks notice.", "Expenses are paid."])
    second = model.embed_documents(["Holidays need two weeks notice.", "Expenses are paid."])

    assert first == second
    assert [len(vector) for vector in first] == [64, 64]
    assert model.spec() == EmbeddingSpec("hashing-v1", "1", 64)
    assert model.embed_query("Holidays need two weeks notice.") == first[0]


def test_stand_in_model_never_returns_a_zero_vector() -> None:
    # Only very common words: no word is counted, so a fixed direction is used instead.
    model = HashingEmbeddingModel()
    [vector] = model.embed_documents(["One. Two. The."])

    assert any(vector)
    validate_vectors([vector], 1, model.dimensions)


def test_chunking_can_use_any_embedding_model() -> None:
    model = HashingEmbeddingModel()
    embedder = ChunkingEmbedder(model)

    assert embedder.name == "hashing-v1"
    assert embedder.embed(["Holidays"]) == model.embed_documents(["Holidays"])


# --- vector indexes -----------------------------------------------------------------------


def test_index_name_comes_from_the_model_name() -> None:
    assert index_name("BAAI/bge-small-en-v1.5") == "ix_embeddings_hnsw_baai_bge_small_en_v1_5"
    assert drop_index_sql("BAAI/bge-small-en-v1.5").endswith(
        "ix_embeddings_hnsw_baai_bge_small_en_v1_5"
    )
    with pytest.raises(ValueError, match="too long"):
        index_name("x" * 60)


def test_migration_creates_exactly_the_index_the_helper_describes() -> None:
    path = BACKEND / "alembic" / "versions" / "72fe9ed984fc_add_embedding_indexes.py"
    spec = importlib.util.spec_from_file_location("phase7_migration", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    assert migration.BGE_SMALL_INDEX == create_index_sql("BAAI/bge-small-en-v1.5", 384)


def test_index_sql_quotes_the_model_name_and_checks_the_size() -> None:
    assert "WHERE model_name = 'it''s'" in create_index_sql("it's", 8)
    with pytest.raises(ValueError, match="1 to 2000"):
        create_index_sql("big", 3072)


# --- choosing the model -------------------------------------------------------------------


def test_settings_choose_the_model() -> None:
    hashing = create_embedding_model(Settings(_env_file=None, embedding_provider="hashing"))
    real = create_embedding_model(
        Settings(_env_file=None, embedding_model="BAAI/bge-small-en-v1.5", embedding_batch_size=8)
    )

    assert isinstance(hashing, HashingEmbeddingModel)
    assert isinstance(real, FastEmbedModel)
    assert (real.name, real.batch_size, real.cache_dir) == (
        "BAAI/bge-small-en-v1.5",
        8,
        Path(".models"),
    )


def test_the_query_prefix_setting_reaches_the_model() -> None:
    prefix = "Represent this sentence for searching relevant passages: "
    model = create_embedding_model(Settings(_env_file=None, embedding_query_prefix=prefix))

    assert isinstance(model, FastEmbedModel)
    assert model.query_prefix == prefix
    assert create_embedding_model(Settings(_env_file=None)).query_prefix == ""


def test_default_settings_use_the_small_bge_model() -> None:
    settings = Settings(_env_file=None)

    assert (settings.embedding_provider, settings.embedding_model) == (
        "fastembed",
        "BAAI/bge-small-en-v1.5",
    )


def test_unsupported_model_is_reported_on_first_use_not_at_startup() -> None:
    model = FastEmbedModel("nobody/no-such-model", cache_dir=MODEL_CACHE)  # no error yet

    with pytest.raises(EmbeddingError, match="does not support"):
        model.spec()


# --- the real default model (only if already downloaded; never downloads in tests) --------


@pytest.mark.skipif(not DEFAULT_MODEL_DOWNLOADED, reason="BAAI/bge-small-en-v1.5 not downloaded")
def test_default_model_embeds_related_texts_closer_together() -> None:
    model = FastEmbedModel("BAAI/bge-small-en-v1.5", cache_dir=MODEL_CACHE)
    texts = [
        "Employees get 25 days of paid holiday every year.",
        "How many vacation days do staff receive annually?",
        "The server rejects uploads larger than 25 megabytes.",
    ]
    vectors = validate_vectors(model.embed_documents(texts), 3, 384)
    query = validate_vectors([model.embed_query(texts[1])], 1, 384)[0]

    def similarity(a: list[float], b: list[float]) -> float:
        return sum(x * y for x, y in zip(a, b, strict=True))

    spec = model.spec()
    assert (spec.name, spec.dimensions) == ("BAAI/bge-small-en-v1.5", 384)
    assert re.fullmatch(r"[0-9a-f]{40}", spec.version)  # the exact model revision
    assert model.max_tokens == 512
    assert similarity(vectors[0], vectors[1]) > similarity(vectors[0], vectors[2])
    assert similarity(query, vectors[0]) > similarity(query, vectors[2])
    # Counting does not cut long texts off at the 512-token limit.
    assert model.count_tokens(["word " * 1000])[0] > 512
