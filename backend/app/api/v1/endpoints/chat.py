"""Chat endpoints: answers to questions about your documents, with citations, and your
conversations (Phase 12)."""

import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated

import anyio
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.api.dependencies import (
    AnswerCacheDep,
    AnswerSlotsDep,
    CurrentUser,
    EmbedderDep,
    LLMProviderDep,
    RerankerDep,
    RetrievalCacheDep,
    SessionFactoryDep,
    SettingsDep,
)
from app.core.exceptions import AnswersInProgressError
from app.core.ratelimit import limited
from app.core.slots import AnswerSlots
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
    slots: AnswerSlotsDep,
):
    """Answer `question` from the newest version of your ready documents, with citations
    to the passages that support each statement. `stream: true` sends Server-Sent Events.
    Only a few answers per user are written at once: more gives 429 `answers_in_progress`."""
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
    # A slot is taken before the spending check, so parallel questions cannot all pass it.
    subject = str(user.id)
    if not await slots.acquire(subject):
        raise AnswersInProgressError()
    streaming = False
    try:
        # Errors found before the answer starts (unknown conversation, search unavailable)
        # are normal JSON errors, also when streaming was asked for.
        prepared = await service.prepare(body)
        if body.stream:
            streaming = True  # the stream gives the slot back when it ends
            return StreamingResponse(
                _releasing(service.stream(prepared), slots, subject),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        return await service.answer(prepared)
    finally:
        if not streaming:
            await slots.release(subject)


async def _releasing(
    events: AsyncIterator[str], slots: AnswerSlots, subject: str
) -> AsyncIterator[str]:
    """The stream's events; the slot is given back however the stream ends (finished,
    failed, or the reader left)."""
    try:
        async with aclosing(events) as stream:
            async for event in stream:
                yield event
    finally:
        with anyio.CancelScope(shield=True):
            await slots.release(subject)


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
