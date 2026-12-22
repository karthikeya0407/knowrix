"""Searching the caller's documents: dense (semantic, Phase 8), sparse (keyword, Phase 9),
hybrid (both, fused, Phase 10) and retrieve (hybrid, then reranked, Phase 11)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.retrieval import RetrievalCache
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.embeddings.base import EmbeddingError, EmbeddingModel
from app.models import User
from app.retrieval.base import RetrievalResult, SearchFilters
from app.retrieval.dense import DenseRetriever
from app.retrieval.hybrid import FusionSettings, HybridRetriever
from app.retrieval.pipeline import RerankedRetriever, RerankSettings
from app.retrieval.rerank import Reranker
from app.retrieval.sparse import SparseRetriever
from app.schemas.search import (
    FusionRequest,
    HybridSearchRequest,
    RetrieveRequest,
    SearchFiltersRequest,
    SearchRequest,
)
from app.services.documents import ADMIN_ROLE

logger = logging.getLogger(__name__)

SEARCH_UNAVAILABLE = "Search is not available right now. Try again later."


class SearchService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        user: User,
        embedder: EmbeddingModel,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        reranker: Reranker | None = None,
        cache: RetrievalCache | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.user = user
        # Repeated searches over unchanged documents are served from the cache (TD-087).
        self.cache = cache
        self.embedder = embedder
        self.reranker = reranker
        self.last_cached = False
        # The same visibility rule as documents (TD-045): administrators search everything.
        self.owner_filter = None if user.role.name == ADMIN_ROLE else user.id
        self.dense = DenseRetriever(session, embedder, ef_search=settings.search_hnsw_ef_search)
        self.sparse = SparseRetriever(session, k1=settings.search_bm25_k1, b=settings.search_bm25_b)
        # Hybrid search runs both retrievers at once, each in a session of its own.
        self.hybrid = (
            HybridRetriever(
                session_factory,
                embedder,
                ef_search=settings.search_hnsw_ef_search,
                k1=settings.search_bm25_k1,
                b=settings.search_bm25_b,
            )
            if session_factory is not None
            else None
        )
        self.reranked = (
            RerankedRetriever(self.hybrid, reranker)
            if self.hybrid is not None and reranker is not None
            else None
        )

    async def search(self, request: SearchRequest) -> tuple[int, RetrievalResult]:
        """Dense or sparse search. Returns the top K used and the results. The question text
        (and the words taken from it) are never logged."""
        top_k = request.top_k or self.settings.search_default_top_k
        filters = search_filters(request.filters)

        async def compute() -> RetrievalResult:
            if request.retriever == "sparse":
                return await self.sparse.retrieve(request.query, self.owner_filter, top_k, filters)
            async with model_errors_become_503():
                return await self.dense.retrieve(
                    request.query, self.owner_filter, top_k, filters, request.min_score
                )

        params = {"retriever": request.retriever, "min_score": request.min_score}
        result = await self._cached(
            request.retriever, request.query, top_k, filters, params, compute
        )
        self._log(request.retriever, top_k, request.filters is not None, result)
        return top_k, result

    async def hybrid_search(self, request: HybridSearchRequest) -> tuple[int, RetrievalResult]:
        """Dense and sparse search at once, fused (TD-081). Returns the top K used and the
        results."""
        if self.hybrid is None:
            raise RuntimeError("hybrid search needs a session factory")
        top_k = request.top_k or self.settings.search_default_top_k
        fusion = fusion_settings(self.settings, request.fusion)
        filters = search_filters(request.filters)
        hybrid = self.hybrid

        async def compute() -> RetrievalResult:
            async with model_errors_become_503():
                return await hybrid.retrieve(
                    request.query, self.owner_filter, top_k, filters, fusion
                )

        params = {"fusion": asdict(fusion)}
        result = await self._cached("hybrid", request.query, top_k, filters, params, compute)
        self._log("hybrid", top_k, request.filters is not None, result)
        return top_k, result

    async def retrieve(self, request: RetrieveRequest) -> tuple[int, RetrievalResult]:
        """Hybrid candidates reranked by the cross-encoder (TD-082). Returns the top K used
        and the results."""
        if self.reranked is None:
            raise RuntimeError("retrieve needs a session factory and a reranker")
        top_k = request.top_k or self.settings.search_default_top_k
        asked = request.rerank
        rerank = RerankSettings(
            enabled=_given(asked and asked.enabled, self.settings.rerank_enabled),
            candidates=_given(asked and asked.candidates, self.settings.rerank_candidates),
        )
        filters = search_filters(request.filters)
        fusion = fusion_settings(self.settings, request.fusion)
        reranked = self.reranked

        async def compute() -> RetrievalResult:
            async with model_errors_become_503():
                return await reranked.retrieve(
                    request.query, self.owner_filter, top_k, filters, fusion, rerank
                )

        params = {"fusion": asdict(fusion), "rerank": asdict(rerank)}
        result = await self._cached("retrieve", request.query, top_k, filters, params, compute)
        self._log("retrieve", top_k, request.filters is not None, result)
        return top_k, result

    async def _cached(
        self,
        kind: str,
        query: str,
        top_k: int,
        filters: SearchFilters,
        params: dict,
        compute,
    ) -> RetrievalResult:
        """The search's result, from the cache when the same search over the same documents
        was done recently. Everything that changes the result is part of the key."""
        if self.cache is None:
            self.last_cached = False
            return await compute()
        key = {
            **params,
            "query": query,
            "top_k": top_k,
            "filters": search_key(filters),
            **retrieval_settings_key(self.settings, self.embedder, self.reranker),
        }
        result, self.last_cached = await self.cache.get_or_compute(
            self.session, kind, self.owner_filter, key, compute
        )
        return result

    def _log(self, retriever: str, top_k: int, filtered: bool, result: RetrievalResult) -> None:
        logger.info(
            "search finished",
            extra={
                "retriever": retriever,
                "results": len(result.results),
                "top_k": top_k,
                "filtered": filtered,
                **{f"{step}_ms": ms for step, ms in result.timings_ms.items()},
            },
        )


def fusion_settings(settings: Settings, asked: FusionRequest | None = None) -> FusionSettings:
    """The request's fusion settings, the server's defaults where it gave none."""
    return FusionSettings(
        method=(asked and asked.method) or settings.search_hybrid_method,
        k=_given(asked and asked.rrf_k, settings.search_rrf_k),
        candidates=_given(asked and asked.candidates, settings.search_hybrid_candidates),
        weights={
            "dense": _given(asked and asked.dense_weight, settings.search_hybrid_dense_weight),
            "sparse": _given(asked and asked.sparse_weight, settings.search_hybrid_sparse_weight),
        },
    )


def search_key(filters: SearchFilters) -> dict:
    return {
        "document_ids": sorted(str(d) for d in filters.document_ids)
        if filters.document_ids
        else None,
        "content_types": sorted(filters.content_types) if filters.content_types else None,
    }


def retrieval_settings_key(settings: Settings, embedder, reranker) -> dict:
    """The server settings and models a search result depends on (for cache keys)."""
    return {
        "embedding_model": getattr(embedder, "name", None),
        "query_prefix": settings.embedding_query_prefix,
        "ef_search": settings.search_hnsw_ef_search,
        "bm25": [settings.search_bm25_k1, settings.search_bm25_b],
        "reranker": getattr(reranker, "name", None),
    }


def _given(value, default):
    """The request's value if it gave one (0 counts), else the server's default."""
    return default if value is None else value


def search_filters(requested: SearchFiltersRequest | None) -> SearchFilters:
    if requested is None:
        return SearchFilters()
    return SearchFilters(
        document_ids=tuple(requested.document_ids) if requested.document_ids else None,
        content_types=tuple(requested.content_types) if requested.content_types else None,
    )


@asynccontextmanager
async def model_errors_become_503(message: str = SEARCH_UNAVAILABLE) -> AsyncIterator[None]:
    """An embedding or reranking model that cannot be used becomes a 503 with a fixed
    message (no model or stack details)."""
    try:
        yield
    except EmbeddingError as exc:
        logger.warning("search failed: model unavailable (%s)", type(exc).__name__)
        raise ServiceUnavailableError(message) from exc
