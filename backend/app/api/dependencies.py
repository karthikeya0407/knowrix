"""Endpoint guards: who is calling, and are they allowed to?"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.answers import AnswerCache
from app.cache.retrieval import RetrievalCache
from app.core.config import Settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token_claims
from app.core.slots import AnswerSlots
from app.db.session import SessionDep
from app.embeddings.base import EmbeddingModel
from app.evaluation.judge import Judge
from app.generation.providers import LLMProvider
from app.jobs.dispatch import JobDispatcher
from app.models import User
from app.repositories.users import UserRepository
from app.retrieval.rerank import Reranker

# Reads "Authorization: Bearer <token>". auto_error=False lets us return our own 401 format.
# It also adds the "Authorize" button to /docs.
_bearer = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """The settings this app was created with (a test app can have its own)."""
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_embedder(request: Request) -> EmbeddingModel:
    """The app's embedding model: one per process, loaded on first use."""
    return request.app.state.embedder


EmbedderDep = Annotated[EmbeddingModel, Depends(get_embedder)]


def get_reranker(request: Request) -> Reranker:
    """The app's reranking model: one per process, loaded on first use."""
    return request.app.state.reranker


RerankerDep = Annotated[Reranker, Depends(get_reranker)]


def get_llm_provider(request: Request) -> LLMProvider:
    """The app's language model provider (one per process)."""
    return request.app.state.llm_provider


LLMProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]


def get_answer_slots(request: Request) -> AnswerSlots:
    """How many answers each user may have being written at once (one per process)."""
    return request.app.state.answer_slots


AnswerSlotsDep = Annotated[AnswerSlots, Depends(get_answer_slots)]


def get_dispatcher(request: Request) -> JobDispatcher:
    """Sends background jobs: to the Redis queue, or inline (Phase 15)."""
    return request.app.state.dispatcher


DispatcherDep = Annotated[JobDispatcher, Depends(get_dispatcher)]


def get_retrieval_cache(request: Request) -> RetrievalCache | None:
    """Cached search results (Phase 16); None when caching is off."""
    return request.app.state.retrieval_cache


RetrievalCacheDep = Annotated[RetrievalCache | None, Depends(get_retrieval_cache)]


def get_answer_cache(request: Request) -> AnswerCache | None:
    """Cached answers (Phase 16); None when caching is off."""
    return request.app.state.answer_cache


AnswerCacheDep = Annotated[AnswerCache | None, Depends(get_answer_cache)]


def get_judge(request: Request) -> Judge:
    """The judge model for evaluation runs (one per process, Phase 14)."""
    return request.app.state.judge


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Makes extra sessions, for work that runs concurrently inside one request (hybrid
    search runs dense and sparse search at the same time; one session cannot)."""
    return request.app.state.database.session_factory


SessionFactoryDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]


async def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """The logged-in user, or 401. The user is re-read from the database on every request,
    so a disabled account or a changed role takes effect immediately."""
    if credentials is None:
        raise AuthenticationError("Not authenticated.")
    user_id, issued_at = decode_access_token_claims(credentials.credentials, settings)
    user = await UserRepository(session).get_with_role(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Invalid or expired token.")
    # A password change or "sign out everywhere" ends tokens issued before it (KI-108).
    ended = user.sessions_valid_after
    if ended is not None and issued_at < int(ended.timestamp()):
        raise AuthenticationError("Invalid or expired token.")
    return user


# Use in an endpoint's parameters: `user: CurrentUser`.
CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*role_names: str) -> Callable[..., Awaitable[User]]:
    """A guard that lets only these roles through, e.g. require_role("administrator")."""

    async def check_role(user: CurrentUser) -> User:
        if user.role.name not in role_names:
            raise PermissionDeniedError("You do not have permission to do this.")
        return user

    return check_role
