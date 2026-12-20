"""Keyword search helpers: phrases, safe query text, and the SQL that makes chunks searchable."""

import importlib.util
from pathlib import Path

import pytest

from app.retrieval import text_search
from app.retrieval.text_search import any_word_query, split_phrases, tsquery_term

BACKEND = Path(__file__).resolve().parents[1]


def test_phrases_are_the_text_in_double_quotes() -> None:
    assert split_phrases('what is "dense retrieval" and "HNSW index"?') == [
        "dense retrieval",
        "HNSW index",
    ]
    assert split_phrases('nothing quoted, or only "  " or an "unclosed one') == []


@pytest.mark.parametrize(
    ("lexeme", "term"),
    [
        ("embed", "'embed'"),
        ("it's", "'it''s'"),
        ("back\\slash", "'back\\\\slash'"),
        ("a&b|!c:*", "'a&b|!c:*'"),
    ],
)
def test_words_are_quoted_so_no_character_is_an_operator(lexeme: str, term: str) -> None:
    assert tsquery_term(lexeme) == term


def test_any_word_matches_with_or() -> None:
    assert any_word_query(["td075", "dens"]) == "'td075' | 'dens'"


def test_migration_creates_exactly_the_functions_the_module_describes() -> None:
    path = BACKEND / "alembic" / "versions" / "1e74b5a864ca_add_chunk_search_vectors.py"
    spec = importlib.util.spec_from_file_location("phase9_migration", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    assert migration.CREATE_IDENTIFIERS_FUNCTION == text_search.CREATE_IDENTIFIERS_FUNCTION
    assert migration.CREATE_SEARCH_VECTOR_FUNCTION == text_search.CREATE_SEARCH_VECTOR_FUNCTION
