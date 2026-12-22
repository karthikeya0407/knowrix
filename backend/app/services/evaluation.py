"""Evaluation runs (Phase 14, TD-085): golden datasets, running them against the pipeline,
storing every question's result, and comparing runs.

A run measures the caller's own documents (an administrator's evaluation account), never other
users' documents. Before it starts, every evidence quote must be found exactly once in those
documents, so a result can never be scored against the wrong text. The run then goes on in
the background, one database session per question, and saves each question's result as soon
as it is measured (progress is visible; a crash loses nothing measured).

- **retrieval** runs search only (dense, sparse, hybrid or hybrid + reranking) and score the
  ranking: Recall@K, Precision@K, MRR, NDCG@K. No language model, no cost.
- **answers** runs go through the same steps as `POST /chat` (`app.services.answering`) and
  score the context, the citations and the decision to answer or abstain; with `judge`, also
  faithfulness, answer relevance and citation support.

A run that would use a paid model must state the most it may spend; it stops when it has
spent that much. Questions, answers and document text are stored in the results, never
logged.
"""

import asyncio
import hashlib
import json
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chunking.engine import SourceBlock, whole_text
from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from app.core.telemetry import instruments, step
from app.core.version import code_version
from app.embeddings.base import EmbeddingError, EmbeddingModel
from app.evaluation import compare, golden
from app.evaluation.judge import (
    JUDGE_PROMPT_VERSION,
    Judge,
    JudgedCitation,
    JudgeRequest,
    Statement,
    citation_support,
    cosine,
    faithfulness,
)
from app.evaluation.metrics import (
    citation_metrics,
    cites_evidence,
    context_metrics,
    summarise,
)
from app.generation.cost import answer_cost
from app.generation.prompts import PROMPT_VERSION
from app.generation.providers import LLMConfigurationError, LLMError, LLMProvider
from app.jobs.lifecycle import heartbeat
from app.models import (
    EvaluationDataset,
    EvaluationMode,
    EvaluationResult,
    EvaluationRun,
    EvaluationRunStatus,
    User,
)
from app.repositories.evaluation import (
    CorpusRepository,
    EvaluationDatasetRepository,
    EvaluationResultRepository,
    EvaluationRunRepository,
)
from app.retrieval.base import RetrievalResult, SearchFilters
from app.retrieval.dense import DenseRetriever
from app.retrieval.evaluation import DatasetError, Span, evidence_spans, score_question
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.pipeline import RerankedRetriever, RerankSettings
from app.retrieval.rerank import Reranker
from app.retrieval.sparse import SparseRetriever
from app.schemas.evaluation import (
    ComparisonResponse,
    DatasetCreateRequest,
    DatasetDetailResponse,
    DatasetListResponse,
    DatasetResponse,
    MetricComparisonResponse,
    ResultListResponse,
    ResultResponse,
    RunCreateRequest,
    RunDetailResponse,
    RunListResponse,
    RunResponse,
    RunSettingsRequest,
)
from app.services.answering import AnswerEngine
from app.services.search import fusion_settings

logger = logging.getLogger(__name__)

RETRIEVAL_KS = (1, 3, 5, 10)
DEFAULT_RETRIEVER = "rerank"
DATASET_NOT_FOUND = "Dataset not found."
RUN_NOT_FOUND = "Evaluation run not found."
INTERRUPTED = "The run stopped because the server restarted. Start a new run."
UNEXPECTED = "The run stopped because of an unexpected error."
NOT_CONFIGURED = "The language model could not be used: it is not configured (credentials?)."
OVER_BUDGET = "Stopped at the spending limit after {done} of {total} questions."
MAX_LISTED_PROBLEMS = 20
# Request settings → the server setting each one overrides.
OVERRIDES = {
    "fusion_method": "search_hybrid_method",
    "rrf_k": "search_rrf_k",
    "hybrid_candidates": "search_hybrid_candidates",
    "dense_weight": "search_hybrid_dense_weight",
    "sparse_weight": "search_hybrid_sparse_weight",
    "rerank_enabled": "rerank_enabled",
    "rerank_candidates": "rerank_candidates",
    "context_tokens": "chat_context_tokens",
    "abstention_enabled": "evidence_abstention_enabled",
    "effort": "llm_effort",
}


class EvaluationService:
    def __init__(self, session: AsyncSession, settings: Settings, user: User) -> None:
        self.session = session
        self.settings = settings
        self.user = user

    # --- datasets ---------------------------------------------------------------------

    async def create_dataset(self, request: DatasetCreateRequest) -> tuple[DatasetResponse, bool]:
        """A new version of the named dataset, or the existing version with exactly these
        questions (False: nothing was created)."""
        items = [question.model_dump() for question in request.questions]
        digest = golden.content_hash(items)
        repository = EvaluationDatasetRepository(self.session)
        same = await repository.find_same(request.name, digest)
        if same is not None:
            return _dataset(same), False
        dataset = await repository.add(
            EvaluationDataset(
                name=request.name,
                version=await repository.latest_version(request.name) + 1,
                description=request.description,
                items=items,
                content_hash=digest,
                created_by_id=self.user.id,
            )
        )
        await self.session.commit()
        logger.info(
            "evaluation dataset created",
            extra={"dataset_id": str(dataset.id), "questions": len(items)},
        )
        return _dataset(dataset), True

    async def list_datasets(self, limit: int, offset: int) -> DatasetListResponse:
        repository = EvaluationDatasetRepository(self.session)
        return DatasetListResponse(
            items=[_dataset(d) for d in await repository.page(limit, offset)],
            total=await repository.count(),
            limit=limit,
            offset=offset,
        )

    async def get_dataset(self, dataset_id: uuid.UUID) -> DatasetDetailResponse:
        dataset = await self._dataset(dataset_id)
        return DatasetDetailResponse(**_dataset(dataset).model_dump(), items=dataset.items)

    async def _dataset(self, dataset_id: uuid.UUID) -> EvaluationDataset:
        dataset = await EvaluationDatasetRepository(self.session).get(dataset_id)
        if dataset is None:
            raise NotFoundError(DATASET_NOT_FOUND)
        return dataset

    # --- runs ---------------------------------------------------------------------------

    async def start_run(self, request: RunCreateRequest) -> RunDetailResponse:
        """Check everything a run needs and queue it. The caller starts `EvaluationRunner.run`
        in the background."""
        dataset = await self._dataset(request.dataset_id)
        items = dataset.items
        if request.question_ids is not None:
            wanted = set(request.question_ids)
            unknown = sorted(wanted - {item["id"] for item in items})
            if unknown:
                raise InvalidRequestError(
                    "Some question ids are not in the dataset.",
                    [{"question_id": q} for q in unknown[:MAX_LISTED_PROBLEMS]],
                )
            items = [item for item in items if item["id"] in wanted]
        settings = run_settings(self.settings, request)
        paid = request.mode == "answers" and settings.llm_provider != "fake"
        limit = request.max_cost_usd
        if paid and limit is None:
            raise InvalidRequestError(
                "This run uses a paid language model: set max_cost_usd, the most it may spend."
            )
        if limit is not None and limit > self.settings.evaluation_max_cost_usd:
            raise InvalidRequestError(
                f"max_cost_usd may be at most {self.settings.evaluation_max_cost_usd:g} "
                "(KNOWRIX_EVALUATION_MAX_COST_USD)."
            )
        corpus, texts = await self._corpus()
        try:
            evidence_spans(golden.from_items(dataset.name, dataset.version, items), texts)
        except DatasetError as exc:
            problems = str(exc).split("; ")
            raise InvalidRequestError(
                "The dataset's evidence does not match your ready documents.",
                [{"problem": p} for p in problems[:MAX_LISTED_PROBLEMS]],
            ) from exc

        runs = EvaluationRunRepository(self.session)
        await runs.lock_starting()
        if await runs.unfinished():
            raise ConflictError("Another evaluation run is still going. Wait until it ends.")
        run = await runs.add(
            EvaluationRun(
                dataset_id=dataset.id,
                mode=EvaluationMode(request.mode),
                label=request.label,
                config=run_config(settings, request, dataset),
                corpus=corpus,
                question_count=len(items),
                simulated=is_simulated(settings, request),
                max_cost_usd=Decimal(str(limit)) if limit is not None else None,
                created_by_id=self.user.id,
            )
        )
        await self.session.commit()
        logger.info(
            "evaluation run queued",
            extra={"run_id": str(run.id), "mode": request.mode, "questions": len(items)},
        )
        return _run_detail(run, dataset, 0)

    async def _corpus(self) -> tuple[dict[str, Any], dict[str, str]]:
        """The caller's ready documents: what is stored with the run, and each file's text
        (keyed by file name, as evidence names files)."""
        repository = CorpusRepository(self.session)
        documents = []
        texts: dict[str, str] = {}
        duplicates = set()
        for document, version, chunks in await repository.documents(self.user.id):
            name = document.original_filename
            if name in texts:
                duplicates.add(name)
                continue
            blocks = await repository.blocks(version.id)
            texts[name] = whole_text(
                [SourceBlock(str(b.kind), b.text, b.start_char) for b in blocks]
            )
            metadata = version.extracted_metadata or {}
            documents.append(
                {
                    "file": name,
                    "document_id": str(document.id),
                    "version": version.version_number,
                    "text_hash": version.text_hash,
                    "chunks": chunks,
                    "chunking": metadata.get("chunking"),
                    "embedding": metadata.get("embedding"),
                }
            )
        if duplicates:
            raise InvalidRequestError(
                "Two of your ready documents have the same file name; evidence would be "
                "ambiguous. Delete or rename one of them.",
                [{"file": name} for name in sorted(duplicates)[:MAX_LISTED_PROBLEMS]],
            )
        fingerprint = hashlib.sha256(
            json.dumps(
                [[d["file"], d["text_hash"], d["chunks"], d["chunking"]] for d in documents],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        return {"documents": documents, "fingerprint": fingerprint}, texts

    async def list_runs(
        self, dataset_id: uuid.UUID | None, limit: int, offset: int
    ) -> RunListResponse:
        runs = EvaluationRunRepository(self.session)
        page = await runs.page(dataset_id, limit, offset)
        done = await EvaluationResultRepository(self.session).counts([r.id for r in page])
        datasets = EvaluationDatasetRepository(self.session)
        items = []
        for run in page:
            dataset = await datasets.get(run.dataset_id)
            items.append(_run(run, dataset, done.get(run.id, 0)))
        return RunListResponse(
            items=items, total=await runs.count(dataset_id), limit=limit, offset=offset
        )

    async def get_run(self, run_id: uuid.UUID) -> RunDetailResponse:
        run, dataset = await self._run(run_id)
        done = await EvaluationResultRepository(self.session).counts([run.id])
        return _run_detail(run, dataset, done.get(run.id, 0))

    async def list_results(self, run_id: uuid.UUID, limit: int, offset: int) -> ResultListResponse:
        run, _ = await self._run(run_id)
        repository = EvaluationResultRepository(self.session)
        done = await repository.counts([run.id])
        return ResultListResponse(
            items=[
                ResultResponse.model_validate(r)
                for r in await repository.page(run.id, limit, offset)
            ],
            total=done.get(run.id, 0),
            limit=limit,
            offset=offset,
        )

    async def compare_runs(
        self, baseline_id: uuid.UUID, candidate_id: uuid.UUID
    ) -> ComparisonResponse:
        baseline, baseline_set = await self._run(baseline_id)
        candidate, candidate_set = await self._run(candidate_id)
        for run in (baseline, candidate):
            if run.status != EvaluationRunStatus.SUCCEEDED:
                raise InvalidRequestError("Only finished runs (status succeeded) can be compared.")
        if baseline_set.content_hash != candidate_set.content_hash:
            raise InvalidRequestError(
                "The runs used different questions (dataset versions); they cannot be compared."
            )
        results = EvaluationResultRepository(self.session)
        a = {
            r.question_id: r.metrics
            for r in await results.all_for(baseline.id)
            if not r.error_message
        }
        b = {
            r.question_id: r.metrics
            for r in await results.all_for(candidate.id)
            if not r.error_message
        }
        warnings = []
        if baseline.corpus.get("fingerprint") != candidate.corpus.get("fingerprint"):
            warnings.append(
                "The documents differ between the runs (text or chunking): a change may come "
                "from the documents, not from the settings."
            )
        if baseline.mode != candidate.mode:
            warnings.append("The runs measured different things (retrieval and answers).")
        if baseline.simulated or candidate.simulated:
            warnings.append("A stand-in model was used: the numbers say nothing about quality.")
        if len(a) != len(b) or a.keys() != b.keys():
            warnings.append("Not every question was measured in both runs; only shared ones count.")
        return ComparisonResponse(
            baseline=_run(baseline, baseline_set, len(a)),
            candidate=_run(candidate, candidate_set, len(b)),
            metrics=[
                MetricComparisonResponse.model_validate(c) for c in compare.compare_runs(a, b)
            ],
            changed_settings=compare.changed_settings(baseline.config, candidate.config),
            warnings=warnings,
        )

    async def _run(self, run_id: uuid.UUID) -> tuple[EvaluationRun, EvaluationDataset]:
        run = await EvaluationRunRepository(self.session).get(run_id)
        if run is None:
            raise NotFoundError(RUN_NOT_FOUND)
        await self.session.refresh(run)
        dataset = await EvaluationDatasetRepository(self.session).get(run.dataset_id)
        assert dataset is not None  # RESTRICT keeps it  # noqa: S101
        return run, dataset


# --- running ------------------------------------------------------------------------------


def run_settings(settings: Settings, request: RunCreateRequest) -> Settings:
    """The server's settings with the run's changes."""
    asked = request.settings
    update = {
        target: getattr(asked, source)
        for source, target in OVERRIDES.items()
        if getattr(asked, source) is not None
    }
    if asked.top_k is not None and request.mode == "answers":
        update["chat_retrieval_top_k"] = asked.top_k
    return settings.model_copy(update=update)


def run_top_k(settings: Settings, request: RunCreateRequest) -> int:
    if request.mode == "answers":
        return settings.chat_retrieval_top_k
    return request.settings.top_k or max(RETRIEVAL_KS)


def is_simulated(settings: Settings, request: RunCreateRequest) -> bool:
    """Whether a stand-in model takes part (tests, development without models)."""
    retriever = DEFAULT_RETRIEVER if request.mode == "answers" else request.retriever
    retriever = retriever or DEFAULT_RETRIEVER
    # Keyword search uses no model at all.
    stand_ins = [retriever != "sparse" and settings.embedding_provider == "hashing"]
    reranked = retriever == "rerank"
    if reranked and settings.rerank_enabled:
        stand_ins.append(settings.rerank_provider == "word-overlap")
    if request.mode == "answers":
        stand_ins.append(settings.llm_provider == "fake")
    return any(stand_ins)


def run_config(settings: Settings, request: RunCreateRequest, dataset: EvaluationDataset) -> dict:
    """Everything that decides the results, so a run can be repeated and two runs compared."""
    config: dict[str, Any] = {
        "mode": request.mode,
        "dataset": {"name": dataset.name, "version": dataset.version, "hash": dataset.content_hash},
        "question_ids": request.question_ids,
        "code": code_version(settings),
        "retrieval": {
            "retriever": DEFAULT_RETRIEVER
            if request.mode == "answers"
            else (request.retriever or DEFAULT_RETRIEVER),
            "top_k": run_top_k(settings, request),
            "embedding_model": settings.embedding_model
            if settings.embedding_provider != "hashing"
            else "hashing",
            "query_prefix": settings.embedding_query_prefix,
            "hnsw_ef_search": settings.search_hnsw_ef_search,
            "bm25": {"k1": settings.search_bm25_k1, "b": settings.search_bm25_b},
            "fusion": {
                "method": settings.search_hybrid_method,
                "rrf_k": settings.search_rrf_k,
                "candidates": settings.search_hybrid_candidates,
                "dense_weight": settings.search_hybrid_dense_weight,
                "sparse_weight": settings.search_hybrid_sparse_weight,
            },
            "rerank": {
                "enabled": settings.rerank_enabled,
                "model": settings.rerank_model
                if settings.rerank_provider != "word-overlap"
                else "word-overlap",
                "candidates": settings.rerank_candidates,
            },
        },
    }
    if request.mode == "answers":
        config["answers"] = {
            "provider": settings.llm_provider,
            "model": settings.llm_model if settings.llm_provider != "fake" else "fake",
            "effort": settings.llm_effort,
            "max_tokens": settings.llm_max_tokens,
            "prompt_version": PROMPT_VERSION,
            "context_tokens": settings.chat_context_tokens,
            "abstention_enabled": settings.evidence_abstention_enabled,
            "evidence_thresholds": settings.evidence_thresholds,
            "withhold_uncited": settings.chat_withhold_uncited,
        }
        config["judge"] = (
            {
                "model": settings.evaluation_judge_model
                if settings.llm_provider != "fake"
                else "fake",
                "effort": settings.evaluation_judge_effort,
                "prompt_version": JUDGE_PROMPT_VERSION,
            }
            if request.judge
            else None
        )
    return config


@dataclass
class _Question:
    position: int
    item: dict[str, Any]
    evidence: list[Span]


class RunStopped(Exception):  # noqa: N818
    """The run cannot go on (model not configured, spending limit)."""


class EvaluationRunner:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        *,
        embedder: EmbeddingModel,
        reranker: Reranker,
        provider: LLMProvider,
        judge: Judge,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.embedder = embedder
        self.reranker = reranker
        self.provider = provider
        self.judge = judge

    async def run(self, run_id: uuid.UUID) -> None:
        """Measure every question of a queued run. Never raises: the outcome is saved."""
        started = time.perf_counter()
        try:
            prepared = await self._start(run_id)
            if prepared is None:
                return
            run, request, questions = prepared
            error = None
            attributes = {
                "knowrix.evaluation.run_id": str(run_id),
                "knowrix.evaluation.mode": request.mode,
            }
            with step("job.evaluation", "job.evaluation", **attributes):
                try:
                    await self._measure(run_id, run, request, questions)
                except RunStopped as exc:
                    error = str(exc)
            await self.finish(run_id, error)
            instruments().jobs.add(
                1, {"kind": "evaluation", "outcome": "failed" if error else "succeeded"}
            )
        except Exception as exc:
            logger.error(
                "evaluation run crashed",
                extra={"run_id": str(run_id), "error_type": type(exc).__name__},
            )
            try:
                await self.finish(run_id, UNEXPECTED)
            except Exception as again:
                logger.error(
                    "could not mark the evaluation run failed",
                    extra={"run_id": str(run_id), "error_type": type(again).__name__},
                )
        logger.info(
            "evaluation run ended",
            extra={"run_id": str(run_id), "seconds": round(time.perf_counter() - started, 1)},
        )

    async def _measure(self, run_id, run, request, questions) -> None:
        async with heartbeat(
            self.session_factory, EvaluationRun, run_id, self.settings.job_heartbeat_seconds
        ):
            if request.mode == "retrieval":
                await self._retrieval(run, request, questions)
            else:
                await self._answers(run, request, questions)

    async def _start(self, run_id: uuid.UUID):
        async with self.session_factory() as session:
            run = await EvaluationRunRepository(session).get(run_id)
            if run is None or run.status != EvaluationRunStatus.QUEUED:
                return None
            dataset = await EvaluationDatasetRepository(session).get(run.dataset_id)
            assert dataset is not None  # noqa: S101
            request = _request_from(run)
            items = dataset.items
            if request.question_ids is not None:
                wanted = set(request.question_ids)
                items = [item for item in items if item["id"] in wanted]
            service = EvaluationService(session, self.settings, _Owner(run.created_by_id))
            _, texts = await service._corpus()
            spans = evidence_spans(golden.from_items(dataset.name, dataset.version, items), texts)
            run.status = EvaluationRunStatus.RUNNING
            run.started_at = run.heartbeat_at = datetime.now(UTC)
            await session.commit()
            questions = [
                _Question(position, item, spans[item["id"]]) for position, item in enumerate(items)
            ]
            return run, request, questions

    # --- retrieval runs -----------------------------------------------------------------

    async def _retrieval(
        self, run: EvaluationRun, request: RunCreateRequest, questions: list[_Question]
    ) -> None:
        settings = run_settings(self.settings, request)
        top_k = run_top_k(settings, request)
        retriever = request.retriever or DEFAULT_RETRIEVER
        owner = run.created_by_id
        # One question at a time, so the measured latencies are not slowed by each other.
        for question in questions:
            async with self.session_factory() as session:
                text = question.item["question"]
                details: dict[str, Any] = {}
                metrics: dict[str, float] = {}
                error = None
                latency = None
                try:
                    result = await self._search(session, settings, retriever, text, owner, top_k)
                    latency = result.timings_ms.get("total")
                    ranked = [_span(item) for item in result.results]
                    if question.evidence:
                        metrics = score_question(
                            [s for s in ranked if s is not None], question.evidence, RETRIEVAL_KS
                        )
                    details = {
                        "results": [
                            {"file": i.filename, "chunk_index": i.chunk_index, "score": i.score}
                            for i in result.results
                        ],
                        "top_score": result.results[0].score if result.results else None,
                        "timings_ms": result.timings_ms,
                    }
                except (EmbeddingError, AppError) as exc:
                    error = f"search failed: {type(exc).__name__}"
                await _save(session, run.id, question, metrics, details, None, latency, None, error)

    async def _search(
        self,
        session: AsyncSession,
        settings: Settings,
        retriever: str,
        text: str,
        owner: uuid.UUID,
        top_k: int,
    ) -> RetrievalResult:
        filters = SearchFilters()
        if retriever == "dense":
            dense = DenseRetriever(session, self.embedder, ef_search=settings.search_hnsw_ef_search)
            return await dense.retrieve(text, owner, top_k, filters)
        if retriever == "sparse":
            sparse = SparseRetriever(session, k1=settings.search_bm25_k1, b=settings.search_bm25_b)
            return await sparse.retrieve(text, owner, top_k, filters)
        hybrid = HybridRetriever(
            self.session_factory,
            self.embedder,
            ef_search=settings.search_hnsw_ef_search,
            k1=settings.search_bm25_k1,
            b=settings.search_bm25_b,
        )
        fusion = fusion_settings(settings)
        if retriever == "hybrid":
            return await hybrid.retrieve(text, owner, top_k, filters, fusion)
        rerank = RerankSettings(
            enabled=settings.rerank_enabled,
            candidates=max(settings.rerank_candidates, top_k),
        )
        return await RerankedRetriever(hybrid, self.reranker).retrieve(
            text, owner, top_k, filters, fusion, rerank
        )

    # --- answer runs --------------------------------------------------------------------

    async def _answers(
        self, run: EvaluationRun, request: RunCreateRequest, questions: list[_Question]
    ) -> None:
        settings = run_settings(self.settings, request)
        engine = AnswerEngine(
            settings,
            embedder=self.embedder,
            reranker=self.reranker,
            session_factory=self.session_factory,
            provider=self.provider,
        )
        limit = run.max_cost_usd
        spent = Decimal("0")
        stop: str | None = None
        done = in_flight = 0
        changed = asyncio.Condition()
        concurrency = 1 if settings.llm_provider == "fake" else settings.evaluation_concurrency
        queue = list(questions)

        def may_start() -> bool | None:
            """True: start the next question. None: wait for one in progress. False: stop.
            With a limit, the first question runs alone to learn what a question costs; then
            a question starts only if the average so far says it still fits. The limit can
            still be passed by about one question's cost."""
            if limit is None:
                return True
            if done == 0:
                return True if in_flight == 0 else None
            if spent >= limit:
                return False
            if spent + (in_flight + 1) * (spent / done) <= limit:
                return True
            return None if in_flight else False

        async def worker() -> None:
            nonlocal spent, stop, done, in_flight
            while True:
                async with changed:
                    while True:
                        if stop is not None or not queue:
                            return
                        decision = may_start()
                        if decision is False:
                            stop = OVER_BUDGET.format(done=done, total=len(questions))
                            return
                        if decision:
                            break
                        await changed.wait()
                    question = queue.pop(0)
                    in_flight += 1
                cost = Decimal("0")
                try:
                    cost = await self._answer(run, request, engine, settings, question)
                except LLMConfigurationError:
                    stop = NOT_CONFIGURED
                finally:
                    async with changed:
                        spent += cost
                        done += 1
                        in_flight -= 1
                        changed.notify_all()

        await asyncio.gather(*(worker() for _ in range(concurrency)))
        async with self.session_factory() as session:
            stored = await EvaluationRunRepository(session).get(run.id)
            if stored is not None:
                stored.cost_usd = spent
                await session.commit()
        if stop is not None:
            raise RunStopped(stop)

    async def _answer(
        self,
        run: EvaluationRun,
        request: RunCreateRequest,
        engine: AnswerEngine,
        settings: Settings,
        question: _Question,
    ) -> Decimal:
        """Answer, score and save one question; returns what it cost."""
        item = question.item
        text = item["question"]
        async with self.session_factory() as session:
            started = time.perf_counter()
            try:
                prepared = await engine.prepare(session, text, run.created_by_id, SearchFilters())
                result = await engine.generate(prepared)
            except LLMConfigurationError:
                raise
            except (LLMError, EmbeddingError, AppError) as exc:
                error = f"answer failed: {type(exc).__name__}"
                await _save(session, run.id, question, {}, {}, None, None, None, error)
                return Decimal("0")
            latency = round((time.perf_counter() - started) * 1000, 2)
            final = engine.check(prepared, result)
            checked = final.checked
            cost = engine.cost(result) or Decimal("0")
            abstained = checked.status in ("not_found", "refused")
            answerable = item["answerable"]
            metrics: dict[str, float] = {
                "abstention_accuracy": float(abstained != answerable),
            }
            context = [
                Span(c.filename, c.start_char, c.end_char)
                for c in prepared.selection.chunks
                if c.start_char is not None and c.end_char is not None
            ]
            if question.evidence:
                metrics |= context_metrics(context, question.evidence)
            raw = sum(len(part.citations) for part in result.parts)
            rejected = checked.uncertainty.get("citations_rejected", 0)
            correct = None
            if not abstained and question.evidence:
                correct = [
                    c.start_char is not None
                    and cites_evidence(
                        Span(c.filename, c.start_char, c.end_char), question.evidence
                    )
                    for c in checked.citations
                ]
            metrics |= citation_metrics(
                correct,
                valid=max(0, raw - rejected),
                rejected=rejected,
                supported_share=None if abstained else checked.uncertainty.get("supported_share"),
            )
            details: dict[str, Any] = {
                "status": checked.status,
                "abstention": final.abstention.reason if final.abstention else None,
                "evidence_level": prepared.evidence.level,
                "top_score": prepared.evidence.top_score,
                "answer": checked.text,
                "withheld_answer": final.withheld,
                "citations": [
                    {
                        "rank": c.rank,
                        "file": c.filename,
                        "quote": c.quote,
                        "correct": correct[i] if correct else None,
                    }
                    for i, c in enumerate(checked.citations)
                ],
                "context": [
                    {"file": c.filename, "start_char": c.start_char, "end_char": c.end_char}
                    for c in prepared.selection.chunks
                ],
                "model": result.model or None,
                "stop_reason": result.stop_reason,
                "usage": {
                    "input_tokens": result.usage.input_tokens,
                    "output_tokens": result.usage.output_tokens,
                },
                "conflicts": len(prepared.conflicts),
            }
            judge_failed = False
            if request.judge and not abstained:
                try:
                    judged, judge_cost = await self._judge(text, prepared, checked)
                    metrics |= judged.pop("metrics")
                    details["judge"] = judged
                    cost += judge_cost
                except LLMConfigurationError:
                    raise
                except (LLMError, EmbeddingError) as exc:
                    judge_failed = True
                    details["judge"] = {"error": type(exc).__name__}
            details["judge_failed"] = judge_failed
            await _save(session, run.id, question, metrics, details, abstained, latency, cost, None)
            return cost

    async def _judge(self, question: str, prepared, checked) -> tuple[dict[str, Any], Decimal]:
        quotes = {c.rank: c.quote for c in checked.citations}
        request = JudgeRequest(
            question=question,
            statements=tuple(
                Statement(
                    s.text,
                    tuple(JudgedCitation(rank, quotes[rank]) for rank in s.citation_ranks),
                )
                for s in checked.segments
            ),
            passages=tuple(c.content for c in prepared.selection.chunks),
        )
        judgement = await self.judge.judge(request)
        verdict = judgement.verdict
        metrics: dict[str, float] = {}
        if (value := faithfulness(verdict)) is not None:
            metrics["faithfulness"] = value
        if (value := citation_support(verdict, list(quotes))) is not None:
            metrics["citation_support"] = value
        generated = [q for q in verdict.questions if q.strip()]
        if generated:
            vectors = await run_in_threadpool(
                lambda: [self.embedder.embed_query(t) for t in [question, *generated]]
            )
            metrics["answer_relevance"] = sum(cosine(vectors[0], v) for v in vectors[1:]) / len(
                generated
            )
        cost = answer_cost(judgement.model, judgement.usage, self.settings.llm_prices)
        return (
            {
                "metrics": metrics,
                "model": judgement.model,
                "claims": [c.model_dump() for c in verdict.claims],
                "citations": [c.model_dump() for c in verdict.citations],
                "questions": generated,
            },
            cost or Decimal("0"),
        )

    async def finish(self, run_id: uuid.UUID, error: str | None) -> None:
        """Summarise what was measured and close the run (failed if `error`). Also used by
        the sweep for a run whose worker stopped."""
        async with self.session_factory() as session:
            run = await EvaluationRunRepository(session).get(run_id)
            if run is None or run.status not in (
                EvaluationRunStatus.QUEUED,
                EvaluationRunStatus.RUNNING,
            ):
                return
            results = await EvaluationResultRepository(session).all_for(run_id)
            run.metrics = summarise([_row(r) for r in results])
            costs = [r.cost_usd for r in results if r.cost_usd is not None]
            if costs:
                run.cost_usd = sum(costs, Decimal("0"))
            run.status = EvaluationRunStatus.FAILED if error else EvaluationRunStatus.SUCCEEDED
            run.error_message = error
            run.finished_at = datetime.now(UTC)
            await session.commit()


async def recover_interrupted_runs(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Mark runs that were queued or running when the server stopped as failed (startup)."""
    async with session_factory() as session:
        runs = await EvaluationRunRepository(session).unfinished()
        for run in runs:
            run.status = EvaluationRunStatus.FAILED
            run.error_message = INTERRUPTED
            run.finished_at = datetime.now(UTC)
        await session.commit()
        return len(runs)


# --- helpers ------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Owner:
    """Just enough of a user for reading the run owner's documents."""

    id: uuid.UUID | None


def _request_from(run: EvaluationRun) -> RunCreateRequest:
    """The run's request, rebuilt from what was stored."""
    stored = run.config
    retrieval = stored["retrieval"]
    return RunCreateRequest.model_construct(
        dataset_id=run.dataset_id,
        mode=stored["mode"],
        label=run.label,
        retriever=retrieval["retriever"] if stored["mode"] == "retrieval" else None,
        settings=_settings_from(stored),
        judge=bool(stored.get("judge")),
        question_ids=stored.get("question_ids"),
        max_cost_usd=float(run.max_cost_usd) if run.max_cost_usd is not None else None,
    )


def _settings_from(stored: dict[str, Any]) -> RunSettingsRequest:
    retrieval = stored["retrieval"]
    fusion = retrieval["fusion"]
    values: dict[str, Any] = {
        "top_k": retrieval["top_k"],
        "fusion_method": fusion["method"],
        "rrf_k": fusion["rrf_k"],
        "hybrid_candidates": fusion["candidates"],
        "dense_weight": fusion["dense_weight"],
        "sparse_weight": fusion["sparse_weight"],
        "rerank_enabled": retrieval["rerank"]["enabled"],
        "rerank_candidates": retrieval["rerank"]["candidates"],
    }
    if answers := stored.get("answers"):
        values |= {
            "context_tokens": answers["context_tokens"],
            "abstention_enabled": answers["abstention_enabled"],
            "effort": answers["effort"],
        }
    return RunSettingsRequest(**values)


def _span(item) -> Span | None:
    if item.start_char is None or item.end_char is None:
        return None
    return Span(item.filename, item.start_char, item.end_char)


async def _save(
    session: AsyncSession,
    run_id: uuid.UUID,
    question: _Question,
    metrics: dict[str, float],
    details: dict[str, Any],
    abstained: bool | None,
    latency: float | None,
    cost: Decimal | None,
    error: str | None,
) -> None:
    item = question.item
    await EvaluationResultRepository(session).add(
        EvaluationResult(
            run_id=run_id,
            question_id=item["id"],
            position=question.position,
            question=item["question"],
            answerable=item["answerable"],
            tags=list(item.get("tags", [])),
            metrics={name: round(value, 6) for name, value in metrics.items()},
            details=details,
            abstained=abstained,
            latency_ms=latency,
            cost_usd=cost,
            error_message=error,
        )
    )
    await session.commit()


def _row(result: EvaluationResult) -> dict[str, Any]:
    return {
        "metrics": result.metrics,
        "tags": result.tags,
        "answerable": result.answerable,
        "abstained": result.abstained,
        "failed": result.error_message is not None,
        "judge_failed": bool((result.details or {}).get("judge_failed")),
        "latency_ms": result.latency_ms,
    }


def _dataset(dataset: EvaluationDataset) -> DatasetResponse:
    return DatasetResponse(
        id=dataset.id,
        name=dataset.name,
        version=dataset.version,
        description=dataset.description,
        content_hash=dataset.content_hash,
        questions=len(dataset.items),
        unanswerable=sum(not item["answerable"] for item in dataset.items),
        created_at=dataset.created_at,
    )


def _run(run: EvaluationRun, dataset: EvaluationDataset, done: int) -> RunResponse:
    return RunResponse(
        id=run.id,
        dataset_id=run.dataset_id,
        dataset_name=dataset.name,
        dataset_version=dataset.version,
        mode=run.mode.value,
        label=run.label,
        status=run.status.value,
        simulated=run.simulated,
        questions=run.question_count,
        questions_done=done,
        metrics=run.metrics,
        cost_usd=float(run.cost_usd or 0),
        max_cost_usd=float(run.max_cost_usd) if run.max_cost_usd is not None else None,
        error_message=run.error_message,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def _run_detail(run: EvaluationRun, dataset: EvaluationDataset, done: int) -> RunDetailResponse:
    return RunDetailResponse(
        **_run(run, dataset, done).model_dump(), config=run.config, corpus=run.corpus
    )
