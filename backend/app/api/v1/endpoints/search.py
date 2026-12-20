"""Search endpoints: `POST /search`, semantic (dense) or keyword (sparse) search over your own
documents."""

from fastapi import APIRouter

from app.api.dependencies import CurrentUser, EmbedderDep, SettingsDep
from app.db.session import SessionDep
from app.schemas.search import SearchRequest, SearchResponse, SearchResultResponse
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
