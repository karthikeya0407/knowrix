"""Answering questions from the caller's documents (Phase 12, TD-083).

prepare  → the conversation (new, or one of the caller's own), recent history, retrieval
           (hybrid + reranking, TD-081 / TD-082), context selection and the model request.
answer   → the model's answer, checked against its sources, priced and saved (one JSON reply).
stream   → the same, as Server-Sent Events: sources, text as it is written, citations, and the
           checked answer at the end. Saving uses a session of its own, because the request's
           session is closed before a streamed response starts (TD-078).

Questions, answers and document text are never logged; logs hold status, counts, tokens,
cost and timings.
"""

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chunking.tokens import ApproximateTokenCounter
from app.core.config import Settings
from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.embeddings.base import EmbeddingModel
from app.generation.answer import check_answer
from app.generation.context import ContextSelection, select_context
from app.generation.cost import answer_cost
from app.generation.prompts import NOT_FOUND_SENTENCE, PROMPT_VERSION, SYSTEM_PROMPT, build_messages
from app.generation.providers import (
    CitationDelta,
    Completed,
    LLMConfigurationError,
    LLMError,
    LLMProvider,
    LLMRequest,
    LLMResult,
    TextDelta,
    TextPart,
    Usage,
)
from app.models import Conversation, Message, MessageRole, User
from app.repositories.chat import CitationRepository, ConversationRepository, MessageRepository
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.pipeline import RerankedRetriever, RerankSettings
from app.retrieval.rerank import Reranker
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    CitationResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    MessageListResponse,
    MessageResponse,
    SegmentResponse,
    SourceResponse,
    UsageResponse,
)
from app.services.documents import ADMIN_ROLE
from app.services.search import fusion_settings, model_errors_become_503, search_filters

logger = logging.getLogger(__name__)

ANSWER_UNAVAILABLE = "Answers are not available right now. Try again later."
CONVERSATION_NOT_FOUND = "Conversation not found."
TITLE_CHARACTERS = 120


@dataclass
class Prepared:
    conversation_id: uuid.UUID
    question: str
    history_turns: int
    selection: ContextSelection
    request: LLMRequest
    retrieval: dict[str, Any]
    retrieval_ms: float


class ChatService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        user: User,
        *,
        embedder: EmbeddingModel,
        reranker: Reranker,
        session_factory: async_sessionmaker[AsyncSession],
        provider: LLMProvider,
    ) -> None:
        self.session = session
        self.settings = settings
        self.user = user
        # Documents: the usual visibility rule (TD-045). Conversations: always the owner's own.
        self.document_owner = None if user.role.name == ADMIN_ROLE else user.id
        self.session_factory = session_factory
        self.provider = provider
        hybrid = HybridRetriever(
            session_factory,
            embedder,
            ef_search=settings.search_hnsw_ef_search,
            k1=settings.search_bm25_k1,
            b=settings.search_bm25_b,
        )
        self.retriever = RerankedRetriever(hybrid, reranker)

    # --- answering ----------------------------------------------------------------------

    async def prepare(self, request: ChatRequest) -> Prepared:
        conversations = ConversationRepository(self.session)
        if request.conversation_id is not None:
            conversation = await conversations.get_owned(request.conversation_id, self.user.id)
            if conversation is None:
                raise NotFoundError(CONVERSATION_NOT_FOUND)
        else:
            conversation = await conversations.add(
                Conversation(owner_id=self.user.id, title=request.question[:TITLE_CHARACTERS])
            )
        conversation_id = conversation.id
        history = await MessageRepository(self.session).recent_exchanges(
            conversation_id, self.settings.chat_history_turns
        )
        await self.session.commit()

        started = time.perf_counter()
        top_k = self.settings.chat_retrieval_top_k
        rerank = RerankSettings(
            enabled=self.settings.rerank_enabled,
            candidates=max(self.settings.rerank_candidates, top_k),
        )
        async with model_errors_become_503(ANSWER_UNAVAILABLE):
            retrieved = await self.retriever.retrieve(
                request.question,
                self.document_owner,
                top_k,
                search_filters(request.filters),
                fusion_settings(self.settings),
                rerank,
            )
        retrieval_ms = round((time.perf_counter() - started) * 1000, 2)
        selection = select_context(
            retrieved.results, self.settings.chat_context_tokens, ApproximateTokenCounter()
        )
        return Prepared(
            conversation_id=conversation_id,
            question=request.question,
            history_turns=len(history),
            selection=selection,
            request=LLMRequest(
                system=SYSTEM_PROMPT,
                messages=build_messages(request.question, selection.chunks, history),
                max_tokens=self.settings.llm_max_tokens,
                effort=self.settings.llm_effort,
            ),
            retrieval={
                "top_k": top_k,
                "candidates": len(retrieved.results),
                "context_chunks": len(selection.chunks),
                "context_tokens": selection.tokens,
                "context_budget": self.settings.chat_context_tokens,
                "skipped_duplicates": selection.skipped_duplicates,
                "skipped_for_budget": selection.skipped_for_budget,
                "reranking": retrieved.reranking,
                "fusion": retrieved.fusion,
                "embedding_model": retrieved.model,
            },
            retrieval_ms=retrieval_ms,
        )

    async def answer(self, prepared: Prepared) -> ChatResponse:
        started = time.perf_counter()
        if not prepared.selection.chunks:
            result = _no_context_result()
        else:
            try:
                result = None
                async for event in self.provider.stream(prepared.request):
                    if isinstance(event, Completed):
                        result = event.result
                if result is None:
                    raise LLMError("the provider ended without a result")
            except LLMError as exc:
                raise _unavailable(exc) from exc
        generation_ms = round((time.perf_counter() - started) * 1000, 2)
        return await self._finish(self.session, prepared, result, generation_ms)

    async def stream(self, prepared: Prepared) -> AsyncIterator[str]:
        """Server-Sent Events. The client gets `sources`, then `delta` (text) and `citation`
        events as the model writes, then `done` with the checked answer, or `error`."""
        yield _event(
            "sources",
            {
                "conversation_id": str(prepared.conversation_id),
                "sources": [s.model_dump(mode="json") for s in _sources(prepared, set())],
            },
        )
        started = time.perf_counter()
        try:
            if not prepared.selection.chunks:
                result = _no_context_result()
                yield _event("delta", {"text": "".join(p.text for p in result.parts)})
            else:
                result = None
                async for event in self.provider.stream(prepared.request):
                    if isinstance(event, TextDelta):
                        yield _event("delta", {"text": event.text})
                    elif isinstance(event, CitationDelta):
                        citation = event.citation
                        yield _event(
                            "citation",
                            {"source": citation.document_index + 1, "quote": citation.cited_text},
                        )
                    elif isinstance(event, Completed):
                        result = event.result
                if result is None:
                    raise LLMError("the provider ended without a result")
            generation_ms = round((time.perf_counter() - started) * 1000, 2)
            async with self.session_factory() as session:
                response = await self._finish(session, prepared, result, generation_ms)
        except LLMError as exc:
            _unavailable(exc)  # logs it
            yield _event("error", {"code": "service_unavailable", "message": ANSWER_UNAVAILABLE})
            return
        yield _event("done", response.model_dump(mode="json"))

    async def _finish(
        self, session: AsyncSession, prepared: Prepared, result: LLMResult, generation_ms: float
    ) -> ChatResponse:
        checked = check_answer(result, prepared.selection.chunks)
        cost = (
            answer_cost(result.model, result.usage, self.settings.llm_prices)
            if result.stop_reason != "no_context"
            else Decimal("0")
        )
        timings = {
            "retrieval": prepared.retrieval_ms,
            "generation": generation_ms,
            "total": round(prepared.retrieval_ms + generation_ms, 2),
        }
        cited = {citation.chunk_id for citation in checked.citations}
        sources = _sources(prepared, cited)
        metadata = {
            "status": checked.status,
            "prompt_version": PROMPT_VERSION,
            "segments": [_segment(s).model_dump(mode="json") for s in checked.segments],
            "uncertainty": checked.uncertainty,
            "sources": [s.model_dump(mode="json") for s in sources],
            "retrieval": prepared.retrieval,
            "history_turns": prepared.history_turns,
            "timings_ms": timings,
            "provider": self.provider.name,
            "request_id": result.request_id,
            "fallback_used": result.fallback_used,
        }
        messages = MessageRepository(session)
        question = await messages.add(
            Message(
                conversation_id=prepared.conversation_id,
                role=MessageRole.USER,
                content=prepared.question,
            )
        )
        answer = await messages.add(
            Message(
                conversation_id=prepared.conversation_id,
                role=MessageRole.ASSISTANT,
                content=checked.text,
                model_name=result.model or None,
                prompt_tokens=result.usage.input_tokens,
                completion_tokens=result.usage.output_tokens,
                cache_read_tokens=result.usage.cache_read_tokens,
                cache_write_tokens=result.usage.cache_write_tokens,
                latency_ms=generation_ms,
                abstained=checked.status == "not_found",
                cost_usd=cost,
                stop_reason=result.stop_reason,
                generation_metadata=metadata,
            )
        )
        await CitationRepository(session).add_many(
            [
                {
                    "message_id": answer.id,
                    "chunk_id": c.chunk_id,
                    "rank": c.rank,
                    "quote": c.quote,
                    "start_char": c.start_char,
                    "end_char": c.end_char,
                    "answer_start": c.answer_start,
                    "answer_end": c.answer_end,
                }
                for c in checked.citations
            ]
        )
        await session.execute(
            update(Conversation)
            .where(Conversation.id == prepared.conversation_id)
            .values(updated_at=func.now())
        )
        await session.commit()
        logger.info(
            "answer finished",
            extra={
                "status": checked.status,
                "citations": len(checked.citations),
                "context_chunks": len(prepared.selection.chunks),
                "input_tokens": result.usage.input_tokens,
                "output_tokens": result.usage.output_tokens,
                "cost_usd": float(cost) if cost is not None else None,
                "stop_reason": result.stop_reason,
                **{f"{step}_ms": ms for step, ms in timings.items()},
            },
        )
        return ChatResponse(
            conversation_id=prepared.conversation_id,
            question_message_id=question.id,
            message_id=answer.id,
            status=checked.status,
            answer=checked.text,
            segments=[_segment(s) for s in checked.segments],
            citations=[_citation(c) for c in checked.citations],
            sources=sources,
            uncertainty=checked.uncertainty,
            model=result.model or None,
            stop_reason=result.stop_reason,
            usage=_usage(result.usage),
            cost_usd=float(cost) if cost is not None else None,
            prompt_version=PROMPT_VERSION,
            timings_ms=timings,
        )

    # --- conversations ------------------------------------------------------------------

    async def list_conversations(self, limit: int, offset: int) -> ConversationListResponse:
        repository = ConversationRepository(self.session)
        items = await repository.list_owned(self.user.id, limit, offset)
        return ConversationListResponse(
            items=[ConversationResponse.model_validate(c) for c in items],
            total=await repository.count_owned(self.user.id),
            limit=limit,
            offset=offset,
        )

    async def get_conversation(self, conversation_id: uuid.UUID) -> ConversationDetailResponse:
        conversation = await self._owned(conversation_id)
        count = await MessageRepository(self.session).count_for_conversation(conversation.id)
        return ConversationDetailResponse(
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            message_count=count,
        )

    async def list_messages(
        self, conversation_id: uuid.UUID, limit: int, offset: int
    ) -> MessageListResponse:
        conversation = await self._owned(conversation_id)
        repository = MessageRepository(self.session)
        messages = await repository.list_for_conversation(conversation.id, limit, offset)
        citations: dict[uuid.UUID, list] = {}
        for citation in await repository.citations_for([m.id for m in messages]):
            citations.setdefault(citation.message_id, []).append(citation)
        return MessageListResponse(
            items=[_message(m, citations.get(m.id, [])) for m in messages],
            total=await repository.count_for_conversation(conversation.id),
            limit=limit,
            offset=offset,
        )

    async def _owned(self, conversation_id: uuid.UUID) -> Conversation:
        conversation = await ConversationRepository(self.session).get_owned(
            conversation_id, self.user.id
        )
        if conversation is None:
            raise NotFoundError(CONVERSATION_NOT_FOUND)
        return conversation


# --- helpers ----------------------------------------------------------------------------


def _event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _unavailable(exc: LLMError) -> ServiceUnavailableError:
    level = logging.ERROR if isinstance(exc, LLMConfigurationError) else logging.WARNING
    logger.log(level, "answer failed: %s (%s)", type(exc).__name__, exc)
    return ServiceUnavailableError(ANSWER_UNAVAILABLE)


def _no_context_result() -> LLMResult:
    """Nothing was retrieved: the model is not called (no cost, no chance to make things up)."""
    return LLMResult(
        parts=[TextPart(f"{NOT_FOUND_SENTENCE} No document matched the question.")],
        stop_reason="no_context",
        model="",
        usage=Usage(),
    )


def _sources(prepared: Prepared, cited: set[uuid.UUID]) -> list[SourceResponse]:
    return [
        SourceResponse(
            number=c.number,
            chunk_id=c.chunk_id,
            document_id=c.document_id,
            document_title=c.document_title,
            filename=c.filename,
            version_number=c.version_number,
            page_number=c.page_number,
            section=c.section,
            retrieval_rank=c.retrieval_rank,
            retrieval_score=c.retrieval_score,
            cited=c.chunk_id in cited,
        )
        for c in prepared.selection.chunks
    ]


def _segment(segment) -> SegmentResponse:
    return SegmentResponse(
        text=segment.text,
        start=segment.start,
        end=segment.end,
        citations=segment.citation_ranks,
        supported=segment.supported,
    )


def _citation(citation) -> CitationResponse:
    return CitationResponse(
        rank=citation.rank,
        chunk_id=citation.chunk_id,
        document_id=citation.document_id,
        document_title=citation.document_title,
        filename=citation.filename,
        version_number=citation.version_number,
        page_number=citation.page_number,
        section=citation.section,
        quote=citation.quote,
        start_char=citation.start_char,
        end_char=citation.end_char,
        answer_start=citation.answer_start,
        answer_end=citation.answer_end,
    )


def _usage(usage: Usage) -> UsageResponse:
    return UsageResponse(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
    )


def _message(message: Message, citations: list) -> MessageResponse:
    if message.role == MessageRole.USER:
        return MessageResponse(
            id=message.id, role="user", content=message.content, created_at=message.created_at
        )
    metadata = message.generation_metadata or {}
    sources = {s["chunk_id"]: s for s in metadata.get("sources", [])}
    return MessageResponse(
        id=message.id,
        role="assistant",
        content=message.content,
        created_at=message.created_at,
        status=metadata.get("status"),
        model=message.model_name,
        usage=UsageResponse(
            input_tokens=message.prompt_tokens or 0,
            output_tokens=message.completion_tokens or 0,
            cache_read_tokens=message.cache_read_tokens or 0,
            cache_write_tokens=message.cache_write_tokens or 0,
        ),
        cost_usd=float(message.cost_usd) if message.cost_usd is not None else None,
        citations=[
            CitationResponse(
                rank=c.rank,
                chunk_id=c.chunk_id,
                document_id=_source(sources, c, "document_id"),
                document_title=_source(sources, c, "document_title"),
                filename=_source(sources, c, "filename"),
                version_number=_source(sources, c, "version_number"),
                page_number=_source(sources, c, "page_number"),
                section=_source(sources, c, "section"),
                quote=c.quote,
                start_char=c.start_char,
                end_char=c.end_char,
                answer_start=c.answer_start,
                answer_end=c.answer_end,
            )
            for c in citations
        ],
    )


def _source(sources: dict[str, dict], citation, field: str):
    """Document details as they were when the answer was made (kept in the metadata, so
    they survive a deleted document)."""
    return sources.get(str(citation.chunk_id), {}).get(field) if citation.chunk_id else None
