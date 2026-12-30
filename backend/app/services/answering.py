"""One question to one checked answer, without conversations or storage (TD-083, TD-084).

`AnswerEngine` is what both `POST /chat` and evaluation runs (Phase 14) use, so an evaluation
measures exactly the pipeline users get:

prepare   retrieval (hybrid + reranking), context selection, the evidence check, possible
          conflicts between sources, and the model request.
generate  the model's answer (or the fixed "not found" answer when the evidence is too weak
          and the model is not asked).
check     the answer checked against its sources; withheld if no citation is valid.
"""

import asyncio
import time
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.answers import AnswerCache, answer_key
from app.cache.retrieval import RetrievalCache
from app.chunking.tokens import ApproximateTokenCounter
from app.core.config import Settings
from app.core.telemetry import step
from app.embeddings.base import EmbeddingModel
from app.generation.abstention import Abstention, after_generation, before_generation
from app.generation.answer import CheckedAnswer, check_answer
from app.generation.conflicts import Conflict, find_conflicts
from app.generation.context import ContextSelection, select_context
from app.generation.cost import answer_cost
from app.generation.evidence import EvidenceAssessment, EvidenceThresholds, assess_evidence
from app.generation.prompts import SYSTEM_PROMPT, build_messages
from app.generation.providers import (
    FakeLLMProvider,
    LLMProvider,
    LLMRequest,
    LLMResult,
    LLMUnavailableError,
    TextPart,
    Usage,
    complete,
)
from app.repositories.evidence import EvidenceRepository
from app.retrieval.base import SearchFilters
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.pipeline import RerankedRetriever, RerankSettings
from app.retrieval.rerank import Reranker
from app.services.search import (
    fusion_settings,
    model_errors_become_503,
    retrieval_settings_key,
    search_key,
)

ANSWER_UNAVAILABLE = "Answers are not available right now. Try again later."
# stop_reason of an answer given without asking the model (abstention before generation).
NOT_ASKED = "not_asked"
# Added to the SDK's own timeouts and retries for the overall deadline of one answer.
DEADLINE_MARGIN_SECONDS = 5.0


@dataclass
class PreparedAnswer:
    question: str
    history_turns: int
    selection: ContextSelection
    request: LLMRequest
    retrieval: dict[str, Any]
    retrieval_ms: float
    evidence: EvidenceAssessment
    # Set when the model is not asked (TD-084).
    abstention: Abstention | None = None
    unknown_terms: list[str] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    owner_id: uuid.UUID | None = None
    # Whether the retrieval and the answer came from the cache (Phase 16).
    retrieval_cached: bool = False
    answer_cached: bool = False


@dataclass
class FinalAnswer:
    checked: CheckedAnswer
    abstention: Abstention | None
    # The model's draft, when it was withheld because none of its citations was valid.
    withheld: str | None = None


class AnswerEngine:
    def __init__(
        self,
        settings: Settings,
        *,
        embedder: EmbeddingModel,
        reranker: Reranker,
        session_factory: async_sessionmaker[AsyncSession],
        provider: LLMProvider,
        retrieval_cache: RetrievalCache | None = None,
        answer_cache: AnswerCache | None = None,
    ) -> None:
        self.settings = settings
        self.provider = provider
        # Chat passes caches (TD-087); evaluation runs do not, so they measure the real work.
        self.retrieval_cache = retrieval_cache
        self.answer_cache = answer_cache if settings.cache_answers_enabled else None
        self.embedder = embedder
        # A last line of defence (Phase 18): the SDK has its own timeout and retries, but no
        # provider may keep a request waiting longer than all of them together.
        self.deadline_seconds = (
            settings.llm_timeout_seconds * (settings.llm_max_retries + 1) + DEADLINE_MARGIN_SECONDS
        )
        hybrid = HybridRetriever(
            session_factory,
            embedder,
            ef_search=settings.search_hnsw_ef_search,
            k1=settings.search_bm25_k1,
            b=settings.search_bm25_b,
        )
        self.retriever = RerankedRetriever(hybrid, reranker)

    async def prepare(
        self,
        session: AsyncSession,
        question: str,
        owner_id: uuid.UUID | None,
        filters: SearchFilters,
        history: Sequence[tuple[str, str]] = (),
    ) -> PreparedAnswer:
        """`owner_id=None` searches every owner's documents (administrators, TD-045)."""
        started = time.perf_counter()
        top_k = self.settings.chat_retrieval_top_k
        rerank = RerankSettings(
            enabled=self.settings.rerank_enabled,
            candidates=max(self.settings.rerank_candidates, top_k),
        )
        fusion = fusion_settings(self.settings)

        async def compute():
            async with model_errors_become_503(ANSWER_UNAVAILABLE):
                return await self.retriever.retrieve(
                    question, owner_id, top_k, filters, fusion, rerank
                )

        retrieval_cached = False
        if self.retrieval_cache is None:
            retrieved = await compute()
        else:
            key = {
                "query": question,
                "top_k": top_k,
                "filters": search_key(filters),
                "fusion": asdict(fusion),
                "rerank": asdict(rerank),
                **retrieval_settings_key(self.settings, self.embedder, self.retriever.reranker),
            }
            retrieved, retrieval_cached = await self.retrieval_cache.get_or_compute(
                session, "retrieve", owner_id, key, compute
            )
        with step("context", "answer.context"):
            selection = select_context(
                retrieved.results, self.settings.chat_context_tokens, ApproximateTokenCounter()
            )
        evidence_repository = EvidenceRepository(session)
        dates = await evidence_repository.upload_dates([c.document_id for c in selection.chunks])
        selection = replace(
            selection,
            chunks=[replace(c, updated_at=dates.get(c.document_id)) for c in selection.chunks],
        )
        scorer = self.retriever.reranker.name if retrieved.reranking is not None else None
        evidence = assess_evidence(
            question,
            [result.score for result in retrieved.results],
            [chunk.content for chunk in selection.chunks],
            scorer=scorer,
            thresholds=self._thresholds(scorer),
            top_sections=sections_of_best(retrieved.results),
        )
        unknown_terms: list[str] = []
        abstention = None
        if self.settings.evidence_abstention_enabled:
            if evidence.level == "weak" and evidence.missing_terms:
                unknown_terms = await evidence_repository.unknown_terms(
                    evidence.missing_terms, owner_id, filters
                )
            abstention = before_generation(evidence, unknown_terms)
        elif evidence.level == "none":
            abstention = before_generation(evidence)
        await session.commit()
        retrieval_ms = round((time.perf_counter() - started) * 1000, 2)
        return PreparedAnswer(
            question=question,
            history_turns=len(history),
            selection=selection,
            request=LLMRequest(
                system=SYSTEM_PROMPT,
                messages=build_messages(question, selection.chunks, history),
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
                "cached": retrieval_cached,
            },
            retrieval_ms=retrieval_ms,
            evidence=evidence,
            abstention=abstention,
            unknown_terms=unknown_terms,
            conflicts=[] if abstention else find_conflicts(selection.chunks),
            owner_id=owner_id,
            retrieval_cached=retrieval_cached,
        )

    def _thresholds(self, scorer: str | None) -> EvidenceThresholds | None:
        values = self.settings.evidence_thresholds.get(scorer) if scorer else None
        return EvidenceThresholds(**values) if values else None

    async def generate(self, prepared: PreparedAnswer) -> LLMResult:
        """The whole answer at once. Raises `LLMError` if the model cannot be used."""
        if prepared.abstention is not None:
            return not_asked_result(prepared.abstention)
        cached = await self.cached_answer(prepared)
        if cached is not None:
            return cached
        try:
            async with asyncio.timeout(self.deadline_seconds):
                result = await complete(self.provider, prepared.request)
        except TimeoutError as exc:
            raise LLMUnavailableError("the model did not answer in time") from exc
        await self.remember(prepared, result)
        return result

    def _answer_key(self, prepared: PreparedAnswer) -> str:
        model = getattr(self.provider, "model", self.settings.llm_model)
        return answer_key(self.provider.name, model, prepared.owner_id, prepared.request)

    async def cached_answer(self, prepared: PreparedAnswer) -> LLMResult | None:
        """The answer to exactly this request, if one was kept (costs nothing)."""
        if self.answer_cache is None or prepared.abstention is not None:
            return None
        result = await self.answer_cache.get(self._answer_key(prepared))
        prepared.answer_cached = result is not None
        return result

    async def remember(self, prepared: PreparedAnswer, result: LLMResult) -> None:
        if self.answer_cache is not None and prepared.abstention is None:
            await self.answer_cache.set(self._answer_key(prepared), result)

    def check(self, prepared: PreparedAnswer, result: LLMResult) -> FinalAnswer:
        checked = check_answer(result, prepared.selection.chunks)
        abstention = prepared.abstention or after_generation(
            checked.status, self.settings.chat_withhold_uncited
        )
        if abstention is None or abstention.reason != "no_valid_citations":
            return FinalAnswer(checked, abstention)
        shown = CheckedAnswer(
            text=abstention.text,
            status="not_found",
            segments=[],
            citations=[],
            uncertainty={**checked.uncertainty, "unsupported_segments": []},
        )
        return FinalAnswer(shown, abstention, withheld=checked.text)

    def cost(self, result: LLMResult, cached: bool = False) -> Decimal | None:
        """US dollars: 0 when the model was not asked or the answer came from the cache. A
        paid model without a price (a refusal fallback, say) is priced as the configured model,
        so the daily spending limit still counts it. None for the free stand-in without a
        price, or when nothing has a price."""
        if result.stop_reason == NOT_ASKED or cached:
            return Decimal("0")
        prices = self.settings.llm_prices
        cost = answer_cost(result.model, result.usage, prices)
        provider = getattr(getattr(self, "provider", None), "name", None)
        if cost is None and provider != FakeLLMProvider.name:
            cost = answer_cost(self.settings.llm_model, result.usage, prices)
        return cost


def not_asked_result(abstention: Abstention) -> LLMResult:
    """The evidence is too weak: the model is not called (no cost, no chance to make things
    up), and the answer says why."""
    return LLMResult(
        parts=[TextPart(abstention.text)], stop_reason=NOT_ASKED, model="", usage=Usage()
    )


# How many of the best passages' sections a question may name to be asked rather than
# refused (KI-100, KI-101): a summary that mentions "projects" can outrank the PROJECTS
# section itself.
NAMED_SECTION_PASSAGES = 3


def sections_of_best(results: Sequence[Any], count: int = NAMED_SECTION_PASSAGES) -> list[str]:
    """The sections of the `count` best-scored passages, without repeats, best first."""
    best = sorted(results, key=lambda result: result.score, reverse=True)[:count]
    return list(dict.fromkeys(s for result in best for s in _sections(result.metadata)))


def _sections(metadata: dict) -> list[str]:
    """The sections a chunk touches (older chunks record only the first)."""
    sections = metadata.get("sections") or [metadata.get("section")]
    return [section for section in sections if isinstance(section, str) and section]
