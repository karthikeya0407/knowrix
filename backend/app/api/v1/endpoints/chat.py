"""Chat endpoints: answers to questions about your documents, with citations, and your
conversations (Phase 12)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.api.dependencies import (
    AnswerCacheDep,
    CurrentUser,
    EmbedderDep,
    LLMProviderDep,
    RerankerDep,
    RetrievalCacheDep,
    SessionFactoryDep,
    SettingsDep,
)
from app.core.ratelimit import limited
from app.db.session import SessionDep
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    MessageListResponse,
)
from app.services.chat import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def _service(
    session, settings, user, embedder, reranker, session_factory, provider, caches=(None, None)
):
    return ChatService(
        session,
        settings,
        user,
        embedder=embedder,
        reranker=reranker,
        session_factory=session_factory,
        provider=provider,
        retrieval_cache=caches[0],
        answer_cache=caches[1],
    )


@router.post(
    "",
    response_model=ChatResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
    dependencies=[limited("chat")],
)
async def chat(
    body: ChatRequest,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    reranker: RerankerDep,
    session_factory: SessionFactoryDep,
    provider: LLMProviderDep,
    retrieval_cache: RetrievalCacheDep,
    answer_cache: AnswerCacheDep,
):
    """Answer `question` from the newest version of your ready documents, with citations
    to the passages that support each statement. `stream: true` sends Server-Sent Events."""
    service = _service(
        session,
        settings,
        user,
        embedder,
        reranker,
        session_factory,
        provider,
        (retrieval_cache, answer_cache),
    )
    # Errors found before the answer starts (unknown conversation, search unavailable) are
    # normal JSON errors, also when streaming was asked for.
    prepared = await service.prepare(body)
    if body.stream:
        return StreamingResponse(
            service.stream(prepared),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return await service.answer(prepared)


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    reranker: RerankerDep,
    session_factory: SessionFactoryDep,
    provider: LLMProviderDep,
    limit: Limit = 20,
    offset: Offset = 0,
) -> ConversationListResponse:
    """Your conversations, most recently active first."""
    service = _service(session, settings, user, embedder, reranker, session_factory, provider)
    return await service.list_conversations(limit, offset)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    reranker: RerankerDep,
    session_factory: SessionFactoryDep,
    provider: LLMProviderDep,
) -> ConversationDetailResponse:
    service = _service(session, settings, user, embedder, reranker, session_factory, provider)
    return await service.get_conversation(conversation_id)


@router.get("/conversations/{conversation_id}/messages", response_model=MessageListResponse)
async def list_messages(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    settings: SettingsDep,
    embedder: EmbedderDep,
    reranker: RerankerDep,
    session_factory: SessionFactoryDep,
    provider: LLMProviderDep,
    limit: Limit = 50,
    offset: Offset = 0,
) -> MessageListResponse:
    """The conversation's questions and answers in order, with each answer's citations."""
    service = _service(session, settings, user, embedder, reranker, session_factory, provider)
    return await service.list_messages(conversation_id, limit, offset)
