"""Dense (semantic) retrieval: embed the question, then find the nearest chunk vectors.

The question is embedded with the same model that embedded the chunks (only vectors of the
current model version are searched), in a worker thread so the event loop stays free. The
database returns cosine distances through the model's HNSW index; they become similarity
scores from 0 to 1.
"""

import time
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.telemetry import step
from app.embeddings.base import EmbeddingModel, EmbeddingSpec
from app.embeddings.validation import validate_vectors
from app.repositories.embeddings import EmbeddingRepository, NearChunk
from app.retrieval.base import RetrievalResult, RetrievedChunk, SearchFilters


def similarity_score(distance: float) -> float:
    """Cosine distance (0 = same direction, 2 = opposite) → cosine similarity, kept within
    0–1. Negative similarity (opposite meaning) does not occur in practice and becomes 0."""
    return round(min(1.0, max(0.0, 1.0 - distance)), 6)


class DenseRetriever:
    """Semantic search over the chunks one user may see."""

    def __init__(
        self,
        session: AsyncSession,
        embedder: EmbeddingModel,
        *,
        ef_search: int | None = None,
    ) -> None:
        self.embeddings = EmbeddingRepository(session)
        self.embedder = embedder
        self.ef_search = ef_search

    async def retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
        min_score: float | None = None,
    ) -> RetrievalResult:
        with step("dense", "retrieval.dense", **{"knowrix.top_k": top_k}) as span:
            result = await self._retrieve(query, owner_id, top_k, filters, min_score)
            span.set_attribute("knowrix.results", len(result.results))
            return result

    async def _retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
        min_score: float | None = None,
    ) -> RetrievalResult:
        """The `top_k` chunks closest in meaning to `query`, best first.

        `owner_id=None` searches every owner's documents (administrators only). Results
        below `min_score` are left out, so fewer than `top_k` may come back.
        """
        filters = filters or SearchFilters()
        started = time.perf_counter()
        model = getattr(self.embedder, "name", "unknown")
        with step(
            "embedding",
            f"embeddings {model}",
            **{"gen_ai.operation.name": "embeddings", "gen_ai.request.model": model},
        ):
            spec, vector = await run_in_threadpool(self._embed_query, query)
        embedded = time.perf_counter()
        near = await self.embeddings.nearest(
            spec,
            vector,
            top_k,
            owner_id,
            document_ids=filters.document_ids,
            content_types=filters.content_types,
            ef_search=self.ef_search,
        )
        searched = time.perf_counter()

        results = [_result(rank, item) for rank, item in enumerate(near, start=1)]
        if min_score is not None:
            results = [result for result in results if result.score >= min_score]
        return RetrievalResult(
            results=results,
            model=spec.describe(),
            timings_ms={
                "embedding": round((embedded - started) * 1000, 2),
                "search": round((searched - embedded) * 1000, 2),
                "total": round((searched - started) * 1000, 2),
            },
        )

    def _embed_query(self, query: str) -> tuple[EmbeddingSpec, list[float]]:
        spec = self.embedder.spec()
        [vector] = validate_vectors([self.embedder.embed_query(query)], 1, spec.dimensions)
        return spec, vector


def _result(rank: int, item: NearChunk) -> RetrievedChunk:
    chunk = item.chunk
    return RetrievedChunk(
        rank=rank,
        score=similarity_score(item.distance),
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
