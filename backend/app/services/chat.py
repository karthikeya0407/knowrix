"""Answering questions from the caller's documents (Phase 12, TD-083).

prepare  → the conversation (new, or one of the caller's own), recent history, and the
           answering steps before the model (`app.services.answering`, shared with evaluation).
answer   → the model's answer, checked against its sources, priced and saved (one JSON reply).
stream   → the same, as Server-Sent Events: sources, text as it is written, citations, and the
           checked answer at the end. Saving uses a session of its own, because the request's
           session is closed before a streamed response starts (TD-078).

When the evidence is too weak, the model is not asked and the answer says so (abstention,
TD-084); an answer whose citations all fail the check is withheld the same way.

Questions, answers and document text are never logged; logs hold status, counts, tokens,
cost and timings.
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.answers import AnswerCache
from app.cache.retrieval import RetrievalCache
from app.core.config import Settings
from app.core.exceptions import NotFoundError, ServiceUnavailableError, SpendingLimitError
from app.embeddings.base import EmbeddingModel
from app.generation.abstention import Abstention
from app.generation.answer import CheckedAnswer
from app.generation.conflicts import Conflict
from app.generation.context import ContextChunk
from app.generation.instrumented import record_answer
from app.generation.prompts import PROMPT_VERSION
from app.generation.providers import (
    CitationDelta,
    Completed,
    LLMConfigurationError,
    LLMError,
    LLMProvider,
    LLMResult,
    LLMUnavailableError,
    TextDelta,
    TextPart,
    Usage,
)
from app.models import Conversation, Message, MessageRole, User
from app.repositories.chat import CitationRepository, ConversationRepository, MessageRepository
from app.repositories.evidence import EvidenceRepository
from app.retrieval.rerank import Reranker
from app.schemas.chat import (
    AbstentionResponse,
    ChatRequest,
    ChatResponse,
    CitationResponse,
    ConflictResponse,
    ConflictSideResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    EvidenceResponse,
    MessageListResponse,
    MessageResponse,
    SegmentResponse,
    SourceResponse,
    UsageResponse,
)
from app.services.answering import (
    ANSWER_UNAVAILABLE,
    AnswerEngine,
    PreparedAnswer,
    not_asked_result,
)
from app.services.search import search_filters

logger = logging.getLogger(__name__)

CONVERSATION_NOT_FOUND = "Conversation not found."
TITLE_CHARACTERS = 120
# The stop reason saved for a streamed answer that did not finish: the reader left, or the
# model failed part-way. The tokens were still paid for (estimated at about four characters per
# token), so they count towards the daily spending limit.
UNFINISHED_STOP_REASON = "unfinished"
CHARACTERS_PER_TOKEN = 4


@dataclass
class Prepared:
    conversation_id: uuid.UUID
    answer: PreparedAnswer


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
        retrieval_cache: RetrievalCache | None = None,
        answer_cache: AnswerCache | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.user = user
        # Answers come only from the asker's own documents, administrators' too (KI-109):
        # another user's document could carry instructions aimed at the model, and an
        # administrator's question must not hand them to it. Conversations: the owner's own.
        self.document_owner = user.id
        self.session_factory = session_factory
        self.provider = provider
        self.engine = AnswerEngine(
            settings,
            embedder=embedder,
            reranker=reranker,
            session_factory=session_factory,
            provider=provider,
            retrieval_cache=retrieval_cache,
            answer_cache=answer_cache,
        )

    # --- answering ----------------------------------------------------------------------

    async def prepare(self, request: ChatRequest) -> Prepared:
        await self._check_spending()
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

        prepared = await self.engine.prepare(
            self.session,
            request.question,
            self.document_owner,
            search_filters(request.filters),
            history,
        )
        return Prepared(conversation_id, prepared)

    async def _check_spending(self) -> None:
        """Refuse new answers once today's answers (UTC) have cost the user's daily limit, or
        everyone's answers together the server's."""
        limit = self.settings.chat_daily_spend_limit_usd
        if not limit and not self.settings.chat_total_daily_spend_limit_usd:
            return
        now = datetime.now(UTC)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        retry_after = int((midnight + timedelta(days=1) - now).total_seconds()) + 1
        messages = MessageRepository(self.session)
        if limit and await messages.spent_since(self.user.id, midnight) >= limit:
            raise SpendingLimitError(
                f"Your answers today have cost the daily limit (${limit:g}). "
                "Try again tomorrow (UTC).",
                retry_after,
            )
        total = self.settings.chat_total_daily_spend_limit_usd
        if total and await messages.spent_by_everyone_since(midnight) >= total:
            raise SpendingLimitError(
                "This Knowrix has reached today's spending limit for answers. "
                "Try again tomorrow (UTC).",
                retry_after,
            )

    async def answer(self, prepared: Prepared) -> ChatResponse:
        started = time.perf_counter()
        try:
            result = await self.engine.generate(prepared.answer)
        except LLMError as exc:
            raise _unavailable(exc) from exc
        generation_ms = round((time.perf_counter() - started) * 1000, 2)
        return await self._finish(self.session, prepared, result, generation_ms)

    async def stream(self, prepared: Prepared) -> AsyncIterator[str]:
        """Server-Sent Events. The client gets `sources`, then `delta` (text) and `citation`
        events as the model writes, then `done` with the checked answer, or `error`."""
        answer = prepared.answer
        stale = self._stale_sources(answer.selection.chunks)
        yield _event(
            "sources",
            {
                "conversation_id": str(prepared.conversation_id),
                "sources": [s.model_dump(mode="json") for s in _sources(answer, set(), stale)],
            },
        )
        started = time.perf_counter()
        streamed: list[str] = []
        model_called = saved = interrupted = False
        try:
            if answer.abstention is not None:
                result = not_asked_result(answer.abstention)
                yield _event("delta", {"text": "".join(p.text for p in result.parts)})
            elif (result := await self.engine.cached_answer(answer)) is not None:
                # The same request was answered recently: replay it without a model call.
                for part in result.parts:
                    yield _event("delta", {"text": part.text})
                    for citation in part.citations:
                        yield _event(
                            "citation",
                            {"source": citation.document_index + 1, "quote": citation.cited_text},
                        )
            else:
                result = None
                model_called = True
                stream = self.provider.stream(answer.request)
                async for event in _until(stream, self.engine.deadline_seconds):
                    if isinstance(event, TextDelta):
                        streamed.append(event.text)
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
                await self.engine.remember(answer, result)
            generation_ms = round((time.perf_counter() - started) * 1000, 2)
            async with self.session_factory() as session:
                response = await self._finish(session, prepared, result, generation_ms)
            saved = True
        except LLMError as exc:
            _unavailable(exc)  # logs it
            yield _event("error", {"code": "service_unavailable", "message": ANSWER_UNAVAILABLE})
            return
        except (GeneratorExit, asyncio.CancelledError):
            interrupted = True  # the reader left: closed the tab or pressed Stop
            raise
        finally:
            # Leaving mid-answer, or a failure after the model started writing, still cost
            # tokens: without this, stopping just before the end would never count against the
            # daily limit. A model that failed before writing anything (a connection error)
            # was not paid for, and nothing is saved.
            if model_called and not saved and (interrupted or streamed):
                await self._record_unfinished(prepared, "".join(streamed), started)
        yield _event("done", response.model_dump(mode="json"))

    async def _record_unfinished(self, prepared: Prepared, text: str, started: float) -> None:
        """Save a streamed answer that did not finish, with an estimate of what it cost."""
        request = prepared.answer.request
        prompt = len(request.system) + len(json.dumps(request.messages, default=str))
        usage = Usage(
            input_tokens=prompt // CHARACTERS_PER_TOKEN + 1,
            output_tokens=len(text) // CHARACTERS_PER_TOKEN + 1,
        )
        model = str(getattr(self.provider, "model", self.settings.llm_model))
        result = LLMResult(
            parts=[TextPart(text, [])] if text else [],
            stop_reason=UNFINISHED_STOP_REASON,
            model=model,
            usage=usage,
        )
        cost = self.engine.cost(result)
        # A disconnected reader cancels this request; the record must still be written.
        with anyio.CancelScope(shield=True):
            try:
                async with self.session_factory() as session:
                    messages = MessageRepository(session)
                    await messages.add(
                        Message(
                            conversation_id=prepared.conversation_id,
                            role=MessageRole.USER,
                            content=prepared.answer.question,
                        )
                    )
                    await messages.add(
                        Message(
                            conversation_id=prepared.conversation_id,
                            role=MessageRole.ASSISTANT,
                            content=text,
                            model_name=model,
                            prompt_tokens=usage.input_tokens,
                            completion_tokens=usage.output_tokens,
                            latency_ms=round((time.perf_counter() - started) * 1000, 2),
                            cost_usd=cost,
                            stop_reason=UNFINISHED_STOP_REASON,
                            generation_metadata={
                                "status": "unverified",
                                "unfinished": True,
                                "prompt_version": PROMPT_VERSION,
                            },
                        )
                    )
                    await session.commit()
            except Exception as exc:
                logger.warning(
                    "could not record an unfinished answer",
                    extra={"error_type": type(exc).__name__},
                )
                return
        logger.info(
            "answer unfinished",
            extra={"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
        )

    async def _finish(
        self, session: AsyncSession, prepared: Prepared, result: LLMResult, generation_ms: float
    ) -> ChatResponse:
        answered = prepared.answer
        final = self.engine.check(answered, result)
        checked, abstention = final.checked, final.abstention
        uncertainty = self._uncertainty(answered, checked)
        cost = self.engine.cost(result, cached=answered.answer_cached)
        timings = {
            "retrieval": answered.retrieval_ms,
            "generation": generation_ms,
            "total": round(answered.retrieval_ms + generation_ms, 2),
        }
        cited = {citation.chunk_id for citation in checked.citations}
        sources = _sources(answered, cited, self._stale_sources(answered.selection.chunks))
        evidence = _evidence(answered)
        conflicts = [_conflict(c) for c in answered.conflicts]
        abstained = _abstention(abstention)
        metadata = {
            "status": checked.status,
            "prompt_version": PROMPT_VERSION,
            "segments": [_segment(s).model_dump(mode="json") for s in checked.segments],
            "uncertainty": uncertainty,
            "evidence": evidence.model_dump(mode="json"),
            "abstention": abstained.model_dump(mode="json") if abstained else None,
            "conflicts": [c.model_dump(mode="json") for c in conflicts],
            "withheld_answer": final.withheld,
            "sources": [s.model_dump(mode="json") for s in sources],
            "retrieval": answered.retrieval,
            "history_turns": answered.history_turns,
            "timings_ms": timings,
            "provider": self.provider.name,
            "request_id": result.request_id,
            "fallback_used": result.fallback_used,
            "answer_cached": answered.answer_cached,
        }
        messages = MessageRepository(session)
        question = await messages.add(
            Message(
                conversation_id=prepared.conversation_id,
                role=MessageRole.USER,
                content=answered.question,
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
                    "passage": c.passage or None,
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
        record_answer(
            checked.status,
            abstention.reason if abstention else None,
            answered.answer_cached,
            result.model or None,
            float(cost) if cost is not None else None,
        )
        logger.info(
            "answer finished",
            extra={
                "status": checked.status,
                "evidence_level": answered.evidence.level,
                "abstention": abstention.reason if abstention else None,
                "conflicts": len(conflicts),
                "citations": len(checked.citations),
                "context_chunks": len(answered.selection.chunks),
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
            uncertainty=uncertainty,
            evidence=evidence,
            abstention=abstained,
            conflicts=conflicts,
            model=result.model or None,
            stop_reason=result.stop_reason,
            usage=_usage(result.usage),
            cost_usd=float(cost) if cost is not None else None,
            prompt_version=PROMPT_VERSION,
            answer_cached=answered.answer_cached,
            timings_ms=timings,
        )

    def _uncertainty(self, prepared: PreparedAnswer, checked: CheckedAnswer) -> dict[str, Any]:
        """The checked answer's uncertainty, plus what the evidence check, the conflict check
        and the sources' ages add (TD-084)."""
        notes = list(checked.uncertainty.get("notes", []))
        if prepared.evidence.level == "weak" and prepared.abstention is None:
            notes.append("The best matching passage is only weakly related to the question.")
        for conflict in prepared.conflicts:
            note = (
                f"Sources {conflict.first.context_number} and {conflict.second.context_number} "
                "may disagree"
            )
            if conflict.newer is not None:
                note += f"; source {conflict.newer} is the more recent"
            notes.append(note + ".")
        stale = self._stale_sources(prepared.selection.chunks)
        if stale and prepared.abstention is None:
            listed = ", ".join(str(number) for number in stale)
            notes.append(
                f"Source(s) {listed} were last uploaded more than "
                f"{self.settings.chat_stale_after_days} days ago and may be out of date."
            )
        return {
            **checked.uncertainty,
            "evidence_level": prepared.evidence.level,
            "conflicts": len(prepared.conflicts),
            "stale_sources": stale,
            "notes": notes,
        }

    def _stale_sources(self, chunks: list[ContextChunk]) -> list[int]:
        limit = datetime.now(UTC) - timedelta(days=self.settings.chat_stale_after_days)
        return [c.number for c in chunks if c.updated_at is not None and c.updated_at < limit]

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
        cited_chunks = []
        for citation in await repository.citations_for([m.id for m in messages]):
            citations.setdefault(citation.message_id, []).append(citation)
            if citation.chunk_id is not None:
                cited_chunks.append(citation.chunk_id)
        superseded = await EvidenceRepository(self.session).superseded_chunks(cited_chunks)
        return MessageListResponse(
            items=[_message(m, citations.get(m.id, []), superseded) for m in messages],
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


async def _until(stream: AsyncIterator, seconds: float) -> AsyncIterator:
    """The provider's events, as long as the whole answer takes less than `seconds` (Phase 18).
    Only the model's time counts, not how fast the client reads."""
    deadline = time.monotonic() + seconds
    iterator = stream.__aiter__()
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LLMUnavailableError("the model did not answer in time")
            try:
                event = await asyncio.wait_for(iterator.__anext__(), remaining)
            except StopAsyncIteration:
                return
            except TimeoutError as exc:
                raise LLMUnavailableError("the model did not answer in time") from exc
            yield event
    finally:
        close = getattr(iterator, "aclose", None)
        if close is not None:
            await close()


def _event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _unavailable(exc: LLMError) -> ServiceUnavailableError:
    level = logging.ERROR if isinstance(exc, LLMConfigurationError) else logging.WARNING
    logger.log(level, "answer failed: %s (%s)", type(exc).__name__, exc)
    return ServiceUnavailableError(ANSWER_UNAVAILABLE)


def _evidence(prepared: PreparedAnswer) -> EvidenceResponse:
    values = prepared.evidence.as_dict()
    return EvidenceResponse(**values, unknown_terms=prepared.unknown_terms)


def _abstention(abstention: Abstention | None) -> AbstentionResponse | None:
    if abstention is None:
        return None
    return AbstentionResponse(reason=abstention.reason, detail=abstention.detail)


def _conflict(conflict: Conflict) -> ConflictResponse:
    def side(value) -> ConflictSideResponse:
        return ConflictSideResponse(
            source=value.context_number,
            document_id=uuid.UUID(value.document_id),
            document_title=value.document_title,
            sentence=value.sentence,
            uploaded_at=value.updated_at,
        )

    return ConflictResponse(
        kind=conflict.kind,
        first=side(conflict.first),
        second=side(conflict.second),
        newer_source=conflict.newer,
    )


def _sources(
    prepared: PreparedAnswer, cited: set[uuid.UUID], stale: list[int]
) -> list[SourceResponse]:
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
            uploaded_at=c.updated_at,
            stale=c.number in stale,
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
        passage=citation.passage or None,
    )


def _usage(usage: Usage) -> UsageResponse:
    return UsageResponse(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
    )


def _message(message: Message, citations: list, superseded: set[uuid.UUID]) -> MessageResponse:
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
        abstention=metadata.get("abstention"),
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
                passage=c.passage,
                source_status=_source_status(c.chunk_id, superseded),
            )
            for c in citations
        ],
    )


def _source(sources: dict[str, dict], citation, field: str):
    """Document details as they were when the answer was made (kept in the metadata, so
    they survive a deleted document)."""
    return sources.get(str(citation.chunk_id), {}).get(field) if citation.chunk_id else None


def _source_status(chunk_id: uuid.UUID | None, superseded: set[uuid.UUID]) -> str:
    """Whether a stored citation's source is still the newest version of its document."""
    if chunk_id is None:
        return "deleted"
    return "superseded" if chunk_id in superseded else "current"
