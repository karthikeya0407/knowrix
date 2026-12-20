"""Search endpoints. Phase 8: `POST /search`, semantic search over your own documents."""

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
    """The chunks closest in meaning to `query`, best first, from the newest version of your
    ready documents (every user's for administrators)."""
    top_k, result = await SearchService(session, settings, user, embedder).dense_search(body)
    return SearchResponse(
        retriever="dense",
        model=result.model,
        top_k=top_k,
        results=[SearchResultResponse.model_validate(item) for item in result.results],
        timings_ms=result.timings_ms,
    )
