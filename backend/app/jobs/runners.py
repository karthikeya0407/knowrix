"""Everything a job needs to run, in one place: the API (inline mode) and the worker build
one `JobRunners` each, with the same models and settings."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.storage import FileStorage
from app.embeddings.base import EmbeddingModel
from app.evaluation.judge import Judge
from app.generation.providers import LLMProvider
from app.jobs.dispatch import JobDispatcher, JobKind
from app.retrieval.rerank import Reranker
from app.services.evaluation import EvaluationRunner
from app.services.ingestion import EmbeddingRunner, IngestionRunner


class JobRunners:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        storage: FileStorage,
        settings: Settings,
        *,
        embedder: EmbeddingModel,
        reranker: Reranker,
        provider: LLMProvider,
        judge: Judge,
        dispatcher: JobDispatcher,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.dispatcher = dispatcher
        self.ingestion = IngestionRunner(session_factory, storage, settings, embedder, dispatcher)
        self.embedding = EmbeddingRunner(session_factory, storage, settings, embedder, dispatcher)
        self.evaluation = EvaluationRunner(
            session_factory,
            settings,
            embedder=embedder,
            reranker=reranker,
            provider=provider,
            judge=judge,
        )

    async def run(self, kind: JobKind, record_id: uuid.UUID) -> None:
        """Run one job or evaluation run. Never raises (each runner records its outcome)."""
        if kind == JobKind.INGESTION:
            await self.ingestion.run(record_id)
        elif kind == JobKind.EMBEDDING:
            await self.embedding.run(record_id)
        else:
            await self.evaluation.run(record_id)
