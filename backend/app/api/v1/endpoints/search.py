"""Search endpoints over your own documents: `POST /search` (semantic or keyword search),
`POST /search/hybrid` (both at once, fused) and `POST /search/retrieve` (hybrid, reranked)."""

from fastapi import APIRouter

from app.api.dependencies import (
    CurrentUser,
    EmbedderDep,
    RerankerDep,
    SessionFactoryDep,
    SettingsDep,
)
from app.db.session import SessionDep
from app.schemas.search import (
    HybridSearchRequest,
    RetrieveRequest,
    SearchRequest,
    SearchResponse,
    SearchResultResponse,
)
from app.services.search import SearchService

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", response_model=SearchResponse)
async def search(
    body: SearchRequest,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
) -> SearchResponse:
    """The chunks that best answer `query`, best first, from the newest version of your ready
    documents (every user's for administrators): closest in meaning (`retriever: dense`, the
    default) or containing its words, ranked by BM25 (`retriever: sparse`)."""
    top_k, result = await SearchService(session, settings, user, embedder).search(body)
    return SearchResponse(
        retriever=body.retriever,
        model=result.model,
        ranking=result.ranking,
        top_k=top_k,
        results=[SearchResultResponse.model_validate(item) for item in result.results],
        timings_ms=result.timings_ms,
    )


@router.post("/hybrid", response_model=SearchResponse)
async def hybrid_search(
    body: HybridSearchRequest,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    session_factory: SessionFactoryDep,
) -> SearchResponse:
    """Semantic and keyword search at the same time, fused into one list (Reciprocal Rank
    Fusion by default), best first. Each result says where each retriever placed it."""
    service = SearchService(session, settings, user, embedder, session_factory)
    top_k, result = await service.hybrid_search(body)
    return SearchResponse(
        retriever="hybrid",
        model=result.model,
        ranking=result.ranking,
        fusion=result.fusion,
        top_k=top_k,
        results=[SearchResultResponse.model_validate(item) for item in result.results],
        timings_ms=result.timings_ms,
    )


@router.post("/retrieve", response_model=SearchResponse)
async def retrieve(
    body: RetrieveRequest,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    session_factory: SessionFactoryDep,
    reranker: RerankerDep,
) -> SearchResponse:
    """The retrieval step for answers: hybrid search finds candidates, a cross-encoder
    reranks them, and the best `top_k` are returned (reranking can be switched off)."""
    service = SearchService(session, settings, user, embedder, session_factory, reranker)
    top_k, result = await service.retrieve(body)
    return SearchResponse(
        retriever="hybrid",
        model=result.model,
        ranking=result.ranking,
        fusion=result.fusion,
        reranking=result.reranking,
        top_k=top_k,
        results=[SearchResultResponse.model_validate(item) for item in result.results],
        timings_ms=result.timings_ms,
    )
