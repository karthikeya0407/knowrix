"""Searching the caller's documents: dense (semantic, Phase 8) or sparse (keyword, Phase 9)."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.embeddings.base import EmbeddingError, EmbeddingModel
from app.models import User
from app.retrieval.base import RetrievalResult, SearchFilters
from app.retrieval.dense import DenseRetriever
from app.retrieval.sparse import SparseRetriever
from app.schemas.search import SearchRequest
from app.services.documents import ADMIN_ROLE

logger = logging.getLogger(__name__)

SEARCH_UNAVAILABLE = "Search is not available right now. Try again later."


class SearchService:
    def __init__(
        self, session: AsyncSession, settings: Settings, user: User, embedder: EmbeddingModel
    ) -> None:
        self.settings = settings
        self.user = user
        # The same visibility rule as documents (TD-045): administrators search everything.
        self.owner_filter = None if user.role.name == ADMIN_ROLE else user.id
        self.dense = DenseRetriever(session, embedder, ef_search=settings.search_hnsw_ef_search)
        self.sparse = SparseRetriever(session, k1=settings.search_bm25_k1, b=settings.search_bm25_b)

    async def search(self, request: SearchRequest) -> tuple[int, RetrievalResult]:
        """Returns the top K used and the results. The question text (and the words taken
        from it) are never logged."""
        top_k = request.top_k or self.settings.search_default_top_k
        filters = SearchFilters()
        if request.filters is not None:
            filters = SearchFilters(
                document_ids=tuple(request.filters.document_ids)
                if request.filters.document_ids
                else None,
                content_types=tuple(request.filters.content_types)
                if request.filters.content_types
                else None,
            )
        if request.retriever == "sparse":
            result = await self.sparse.retrieve(request.query, self.owner_filter, top_k, filters)
        else:
            try:
                result = await self.dense.retrieve(
                    request.query, self.owner_filter, top_k, filters, request.min_score
                )
            except EmbeddingError as exc:
                logger.warning(
                    "search failed: embedding model unavailable (%s)", type(exc).__name__
                )
                raise ServiceUnavailableError(SEARCH_UNAVAILABLE) from exc
        logger.info(
            "search finished",
            extra={
                "retriever": request.retriever,
                "results": len(result.results),
                "top_k": top_k,
                "filtered": request.filters is not None,
                **{f"{step}_ms": ms for step, ms in result.timings_ms.items()},
            },
        )
        return top_k, result
