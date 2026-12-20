"""Database access for keyword (sparse) search: normalising a question with the same SQL
function as the chunks, and ranking the chunks that contain its words with BM25.

PostgreSQL has no BM25 ranking built in (its `ts_rank` functions ignore how rare a word is),
and no BM25 extension is available for this database image, so BM25 is computed in SQL from
the stored `tsvector` (TD-079):

    score(chunk) = Σ over the question's words w in the chunk:
        idf(w) · tf · (k1 + 1) / (tf + k1 · (1 − b + b · length / average length))
    idf(w) = ln(1 + (N − df + 0.5) / (df + 0.5))

tf = how often w occurs in the chunk, length = the chunk's token count, N and the average
length = the chunks the caller may search, df = how many of them contain w. Word statistics
come only from the caller's own searchable chunks, so another user's documents can never
change a score.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import (
    Float,
    Numeric,
    SmallInteger,
    Text,
    bindparam,
    cast,
    column,
    func,
    literal,
    literal_column,
    select,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSQUERY

from app.models import Chunk, Document, DocumentVersion
from app.repositories.search_scope import filtered, searchable
from app.retrieval.text_search import any_word_query

ANALYSE_QUERY = text(
    "SELECT ARRAY(SELECT lexeme FROM unnest(knowrix_search_vector(:query))) AS lexemes, "
    "ARRAY(SELECT q::text FROM unnest(CAST(:phrases AS text[])) AS p, "
    "phraseto_tsquery('english', p) AS q WHERE numnode(q) > 0) AS phrases"
)


@dataclass
class AnalysedQuery:
    # The question's normalised words, as stored in search vectors.
    lexemes: list[str]
    # One tsquery per exact phrase (words in this order, next to each other).
    phrases: list[str]


@dataclass
class MatchedChunk:
    chunk: Chunk
    document_id: uuid.UUID
    score: float
    document_title: str
    filename: str
    content_type: str
    version_number: int


class TextSearchRepository:
    def __init__(self, session) -> None:
        self.session = session

    async def analyse(self, query: str, phrases: Sequence[str]) -> AnalysedQuery:
        """Normalise the question's words with `knowrix_search_vector`, and turn each phrase
        into a phrase query. Phrases with no searchable word ("the of") are dropped."""
        row = (
            await self.session.execute(ANALYSE_QUERY, {"query": query, "phrases": list(phrases)})
        ).one()
        return AnalysedQuery(lexemes=list(row.lexemes), phrases=list(row.phrases))

    async def search(
        self,
        analysed: AnalysedQuery,
        limit: int,
        owner_id: uuid.UUID | None,
        *,
        document_ids: Sequence[uuid.UUID] | None = None,
        content_types: Sequence[str] | None = None,
        k1: float = 1.2,
        b: float = 0.75,
    ) -> list[MatchedChunk]:
        """The `limit` chunks with the highest BM25 score, best first, among the chunks
        containing at least one of the words (and every phrase, if any). Same scope and
        filters as dense search."""
        if not analysed.lexemes:
            return []
        rows = (
            await self.session.execute(
                bm25_query(
                    analysed,
                    limit,
                    owner_id,
                    document_ids=document_ids,
                    content_types=content_types,
                    k1=k1,
                    b=b,
                )
            )
        ).all()
        return [
            MatchedChunk(
                chunk=row.Chunk,
                document_id=row.document_id,
                score=float(row.score),
                document_title=row.title,
                filename=row.original_filename,
                content_type=row.content_type,
                version_number=row.version_number,
            )
            for row in rows
        ]


def bm25_query(
    analysed: AnalysedQuery,
    limit: int,
    owner_id: uuid.UUID | None,
    *,
    document_ids: Sequence[uuid.UUID] | None = None,
    content_types: Sequence[str] | None = None,
    k1: float = 1.2,
    b: float = 0.75,
):
    """Rows of (chunk, document id, title, file name, content type, version number, score),
    best first. See `TextSearchRepository.search`."""
    words = cast(bindparam("any_word", any_word_query(analysed.lexemes)), TSQUERY)

    # N and the average length over everything the caller may search. MATERIALIZED: each
    # step is computed once; PostgreSQL would otherwise inline it into every row.
    stats = (
        searchable(
            select(
                func.count().label("n"), func.avg(Chunk.token_count).label("average_length")
            ).select_from(Chunk),
            owner_id,
        )
        .cte("stats")
        .prefix_with("MATERIALIZED")
    )
    # The searchable chunks containing at least one word (through the GIN index).
    matched = (
        searchable(
            select(Chunk.id.label("chunk_id"), Chunk.token_count, Chunk.search_vector),
            owner_id,
        )
        .where(Chunk.search_vector.op("@@")(words))
        .cte("matched")
        .prefix_with("MATERIALIZED")
    )
    # How often each of the question's words occurs in each matched chunk. setweight marks the
    # question's words (stored words all have the default weight D) and ts_filter keeps only
    # those, inside PostgreSQL's C code: unpacking every word of every chunk as rows and
    # discarding most of them took about 30% longer (PERFORMANCE_REPORT, Phase 9).
    lexemes = bindparam("lexemes", analysed.lexemes, type_=ARRAY(Text))
    question_words_only = func.ts_filter(
        func.setweight(matched.c.search_vector, literal_column("'A'"), lexemes),
        literal_column("'{a}'::\"char\"[]"),
    )
    words_in_chunk = func.unnest(question_words_only).table_valued(
        column("lexeme", Text), column("positions", ARRAY(SmallInteger)), name="word"
    )
    frequencies = (
        select(
            matched.c.chunk_id,
            matched.c.token_count,
            words_in_chunk.c.lexeme,
            func.cardinality(words_in_chunk.c.positions).label("tf"),
        )
        .select_from(matched.join(words_in_chunk, true()))
        .cte("frequencies")
        .prefix_with("MATERIALIZED")
    )
    # How many searchable chunks contain each word.
    document_frequency = (
        select(frequencies.c.lexeme, func.count().label("df"))
        .group_by(frequencies.c.lexeme)
        .cte("document_frequency")
    )
    n = cast(stats.c.n, Numeric)
    df = cast(document_frequency.c.df, Numeric)
    tf = cast(frequencies.c.tf, Numeric)
    idf = func.ln(1 + (n - df + 0.5) / (df + 0.5))
    length_norm = 1 - literal(b) + literal(b) * frequencies.c.token_count / stats.c.average_length
    score = func.sum(idf * tf * (k1 + 1) / (tf + literal(k1) * length_norm))
    scored = (
        select(frequencies.c.chunk_id, cast(score, Float).label("score"))
        .select_from(
            frequencies.join(
                document_frequency, document_frequency.c.lexeme == frequencies.c.lexeme
            ).join(stats, true())
        )
        .group_by(frequencies.c.chunk_id)
        .cte("scored")
    )

    query = (
        select(
            Chunk,
            Document.id.label("document_id"),
            Document.title,
            Document.original_filename,
            Document.content_type,
            DocumentVersion.version_number,
            scored.c.score,
        )
        .join(scored, scored.c.chunk_id == Chunk.id)
        .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
    )
    query = filtered(query, document_ids, content_types)
    for number, phrase in enumerate(analysed.phrases):
        query = query.where(
            Chunk.search_vector.op("@@")(cast(bindparam(f"phrase_{number}", phrase), TSQUERY))
        )
    return query.order_by(scored.c.score.desc(), Chunk.id).limit(limit)
