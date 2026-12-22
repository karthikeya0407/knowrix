"""Sparse (keyword) retrieval: find the chunks containing the question's words, ranked by
BM25 (TD-079).

Good at what dense search blurs: exact names, codes, IDs and rare words (EXPERIMENT_LOG
EXP-A-1: recall@10 0.98 on keyword questions against 0.79 for dense). Weaker on questions
written in other words than the documents (0.67 against 0.80). Phase 10 combines both.

The question is normalised by the same SQL function as the chunks
(app/retrieval/text_search.py). A chunk matches when it contains at least one of the words;
words in double quotes ("dense retrieval") must also appear as that exact phrase.
"""

import time
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.telemetry import step
from app.repositories.text_search import MatchedChunk, TextSearchRepository
from app.retrieval.base import RetrievalResult, RetrievedChunk, SearchFilters
from app.retrieval.text_search import split_phrases

# How the ranking works, returned with every result set so it can be reproduced.
RANKING = "bm25"


class SparseRetriever:
    """Keyword search over the chunks one user may see."""

    def __init__(self, session: AsyncSession, *, k1: float = 1.2, b: float = 0.75) -> None:
        self.text_search = TextSearchRepository(session)
        self.k1 = k1
        self.b = b

    async def retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
    ) -> RetrievalResult:
        with step("sparse", "retrieval.sparse", **{"knowrix.top_k": top_k}) as span:
            result = await self._retrieve(query, owner_id, top_k, filters)
            span.set_attribute("knowrix.results", len(result.results))
            return result

    async def _retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
    ) -> RetrievalResult:
        """The `top_k` chunks with the highest BM25 score for `query`, best first.

        `owner_id=None` searches every owner's documents (administrators only). A question
        with no searchable word (only very common words such as "the") finds nothing.
        """
        filters = filters or SearchFilters()
        started = time.perf_counter()
        analysed = await self.text_search.analyse(query, split_phrases(query))
        analysed_at = time.perf_counter()
        matches = await self.text_search.search(
            analysed,
            top_k,
            owner_id,
            document_ids=filters.document_ids,
            content_types=filters.content_types,
            k1=self.k1,
            b=self.b,
        )
        searched = time.perf_counter()
        return RetrievalResult(
            results=[_result(rank, item) for rank, item in enumerate(matches, start=1)],
            model=None,
            timings_ms={
                "analysis": round((analysed_at - started) * 1000, 2),
                "search": round((searched - analysed_at) * 1000, 2),
                "total": round((searched - started) * 1000, 2),
            },
            ranking={"method": RANKING, "k1": self.k1, "b": self.b},
        )


def _result(rank: int, item: MatchedChunk) -> RetrievedChunk:
    chunk = item.chunk
    return RetrievedChunk(
        rank=rank,
        score=round(item.score, 6),
        chunk_id=chunk.id,
        document_id=item.document_id,
        document_title=item.document_title,
        filename=item.filename,
        content_type=item.content_type,
        version_number=item.version_number,
        chunk_index=chunk.chunk_index,
        content=chunk.content,
        token_count=chunk.token_count,
        page_number=chunk.page_number,
        start_char=chunk.start_char,
        end_char=chunk.end_char,
        metadata=dict(chunk.chunk_metadata or {}),
    )
