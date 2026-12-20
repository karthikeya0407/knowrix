"""Experiment A, part 1: which keyword-search design to build (Phase 9).

Chunks the corpus with the default settings, loads the chunks into a temporary table in the
scratch database (`knowrix_scratch`; nothing is kept after the run), and ranks them for every
question with several PostgreSQL full-text designs:

- text configuration: `english` (stemming, stop words removed), `simple` (no stemming), and
  `english` plus whole identifiers (`TD-075` -> `td075`, `ef_search` -> `efsearch`), so names
  and codes also match as one token;
- query: every word required (`websearch_to_tsquery`, AND) or any word (OR);
- ranking: `ts_rank`, `ts_rank_cd` (PostgreSQL's built-in functions, no word rarity) and
  BM25 computed in SQL (rarer words count more; long chunks do not win by length alone).

Scored with `app.retrieval.evaluation` on the given question sets. Run from `backend/`:
    uv run python -m experiments.sparse_variants <folder>/docs \
        evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json
"""

import argparse
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import psycopg

from app.chunking.config import ChunkingConfig
from app.chunking.engine import chunk_blocks, whole_text
from app.chunking.tokens import ApproximateTokenCounter
from app.core.config import Settings
from app.retrieval.evaluation import Span, average, evidence_spans, load_dataset, score_question
from experiments.chunking_comparison import load_corpus

KS = (1, 3, 5, 10)
TOP = 10
COLUMNS = ("recall@1", "recall@3", "recall@5", "recall@10", "precision@5", "mrr", "ndcg@10")
K1, B = 1.2, 0.75

# Whole identifiers: letters and digits joined by _ . / : or -, written without the joiners.
IDENTIFIERS_SQL = r"""
CREATE FUNCTION pg_temp.identifiers(t text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT coalesce(string_agg(lower(regexp_replace(m[1], '[^A-Za-z0-9]', '', 'g')), ' '), '')
  FROM regexp_matches(t, '([A-Za-z0-9]+(?:[_./:-][A-Za-z0-9]+)+)', 'g') AS m
$$
"""

VECTORS = {
    "english": "to_tsvector('english', content)",
    "simple": "to_tsvector('simple', content)",
    "english + identifiers": (
        "to_tsvector('english', content) || to_tsvector('simple', pg_temp.identifiers(content))"
    ),
    "simple + identifiers": (
        "to_tsvector('simple', content) || to_tsvector('simple', pg_temp.identifiers(content))"
    ),
}


def query_lexemes(cursor: psycopg.Cursor, vector: str, question: str) -> list[str]:
    """The question's words, normalised the same way as the chunks."""
    expression = VECTORS[vector].replace("content", "%(q)s")
    cursor.execute(f"SELECT lexeme FROM unnest({expression})", {"q": question})  # noqa: S608
    return [row[0] for row in cursor.fetchall()]


def tsquery_term(lexeme: str) -> str:
    """One already-normalised word as tsquery text, quoted so no character is an operator."""
    return "'" + lexeme.replace("\\", "\\\\").replace("'", "''") + "'"


@dataclass(frozen=True)
class Variant:
    label: str
    vector: str
    rank: Callable[[psycopg.Cursor, str, str], list[int]]


def column(vector: str) -> str:
    return {
        "english": "v_en",
        "simple": "v_simple",
        "english + identifiers": "v_ident",
        "simple + identifiers": "v_simple_ident",
    }[vector]


def built_in(function: str, mode: str, normalization: int = 0):
    def rank(cursor: psycopg.Cursor, vector: str, question: str) -> list[int]:
        col = column(vector)
        if mode == "and":
            config = "simple" if vector == "simple" else "english"
            query = f"websearch_to_tsquery('{config}', %(q)s)"
            params: dict = {"q": question}
        else:
            lexemes = query_lexemes(cursor, vector, question)
            if not lexemes:
                return []
            query = "CAST(%(q)s AS tsquery)"
            params = {"q": " | ".join(tsquery_term(x) for x in lexemes)}
        cursor.execute(
            f"SELECT id FROM chunks, {query} AS q WHERE {col} @@ q "  # noqa: S608
            f"ORDER BY {function}({col}, q, {normalization}) DESC, id LIMIT {TOP}",
            params,
        )
        return [row[0] for row in cursor.fetchall()]

    return rank


def bm25(k1: float = K1, b: float = B):
    def rank(cursor: psycopg.Cursor, vector: str, question: str) -> list[int]:
        return bm25_rank(cursor, vector, question, k1, b)

    return rank


def bm25_rank(cursor: psycopg.Cursor, vector: str, question: str, k1: float, b: float) -> list[int]:
    col = column(vector)
    lexemes = query_lexemes(cursor, vector, question)
    if not lexemes:
        return []
    terms = [tsquery_term(x) for x in lexemes]
    cursor.execute(
        f"""
        WITH terms AS MATERIALIZED (
            SELECT t.lexeme,
                   (SELECT count(*) FROM chunks WHERE {col} @@ CAST(t.term AS tsquery)) AS df
            FROM unnest(%(lexemes)s::text[], %(terms)s::text[]) AS t(lexeme, term)
        ),
        stats AS MATERIALIZED (SELECT count(*) AS n, avg(tokens) AS avgdl FROM chunks),
        candidates AS (
            SELECT id, tokens, {col} AS vec FROM chunks WHERE {col} @@ CAST(%(q)s AS tsquery)
        )
        SELECT c.id
        FROM candidates c
        CROSS JOIN stats s
        CROSS JOIN LATERAL unnest(c.vec) AS u
        JOIN terms ON terms.lexeme = u.lexeme
        GROUP BY c.id
        ORDER BY sum(
            ln(1 + (s.n - terms.df + 0.5) / (terms.df + 0.5))
            * cardinality(u.positions) * {k1 + 1}
            / (cardinality(u.positions) + {k1} * (1 - {b} + {b} * c.tokens / s.avgdl))
        ) DESC, c.id
        LIMIT {TOP}
        """,  # noqa: S608
        {"lexemes": lexemes, "terms": terms, "q": " | ".join(terms)},
    )
    return [row[0] for row in cursor.fetchall()]


def variants() -> list[Variant]:
    return [
        Variant("english, AND, ts_rank_cd", "english", built_in("ts_rank_cd", "and")),
        Variant("english, OR, ts_rank", "english", built_in("ts_rank", "or")),
        Variant("english, OR, ts_rank_cd", "english", built_in("ts_rank_cd", "or")),
        Variant(
            "english, OR, ts_rank_cd, length-normalised", "english", built_in("ts_rank_cd", "or", 1)
        ),
        Variant("english, OR, BM25", "english", bm25()),
        Variant("simple, OR, BM25", "simple", bm25()),
        Variant("english + identifiers, OR, BM25", "english + identifiers", bm25()),
        Variant("simple + identifiers, OR, BM25", "simple + identifiers", bm25()),
        Variant(
            "english + identifiers, OR, BM25 k1 0.9 b 0.4", "english + identifiers", bm25(0.9, 0.4)
        ),
        Variant(
            "english + identifiers, OR, BM25 k1 1.5 b 0.9", "english + identifiers", bm25(1.5, 0.9)
        ),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Keyword-search designs (Experiment A part 1)")
    parser.add_argument("folder", type=Path, help="the exported docs folder (the corpus)")
    parser.add_argument("datasets", type=Path, nargs="+")
    args = parser.parse_args()

    corpus = load_corpus(args.folder)
    texts = {name: whole_text(blocks) for name, blocks in corpus.items()}
    counter = ApproximateTokenCounter()
    chunks = [
        (name, chunk)
        for name, blocks in corpus.items()
        for chunk in chunk_blocks(blocks, ChunkingConfig(), counter)
    ]
    settings = Settings(database_name="knowrix_scratch")
    with (
        psycopg.connect(
            host=settings.database_host,
            port=settings.database_port,
            user=settings.database_user,
            password=settings.database_password.get_secret_value(),
            dbname=settings.database_name,
        ) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(IDENTIFIERS_SQL)
        cursor.execute(
            "CREATE TEMP TABLE chunks (id int PRIMARY KEY, tokens int, content text, "
            "v_en tsvector, v_simple tsvector, v_ident tsvector, v_simple_ident tsvector)"
        )
        cursor.executemany(
            "INSERT INTO chunks (id, tokens, content) VALUES (%s, %s, %s)",
            [(i, chunk.token_count, chunk.content) for i, (_, chunk) in enumerate(chunks)],
        )
        # Built only from the fixed expressions above, never from input.
        columns = {"v_en": "english", "v_simple": "simple", "v_ident": "english + identifiers"}
        columns["v_simple_ident"] = "simple + identifiers"
        assignments = ", ".join(f"{name} = {VECTORS[vector]}" for name, vector in columns.items())
        cursor.execute("UPDATE chunks SET " + assignments)  # noqa: S608 - fixed SQL
        for col in ("v_en", "v_simple", "v_ident", "v_simple_ident"):
            cursor.execute(f"CREATE INDEX ON chunks USING gin ({col})")
        cursor.execute("ANALYZE chunks")
        print(f"corpus: {len(corpus)} files; chunks: {len(chunks)}")

        for path in args.datasets:
            dataset = load_dataset(path)
            evidence = evidence_spans(dataset, texts)
            print(f"\n{dataset.name} v{dataset.version}: {len(dataset.questions)} questions")
            print("| Variant | " + " | ".join(COLUMNS) + " | No result | Query ms p50 |")
            print("|---" * (len(COLUMNS) + 3) + "|")
            for variant in variants():
                per_question, empty, timings = [], 0, []
                for question in dataset.questions:
                    started = time.perf_counter()
                    ids = variant.rank(cursor, variant.vector, question.question)
                    timings.append((time.perf_counter() - started) * 1000)
                    empty += not ids
                    results = [
                        Span(chunks[i][0], chunks[i][1].start_char, chunks[i][1].end_char)
                        for i in ids
                    ]
                    per_question.append(score_question(results, evidence[question.id], KS))
                scores = average(per_question)
                print(
                    f"| {variant.label} | "
                    + " | ".join(f"{scores[name]:.3f}" for name in COLUMNS)
                    + f" | {empty} | {statistics.median(timings):.1f} |",
                    flush=True,
                )


if __name__ == "__main__":
    main()
