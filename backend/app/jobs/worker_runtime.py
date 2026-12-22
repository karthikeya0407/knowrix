"""What a worker process holds (TD-086): one asyncio event loop in a thread of its own, with
the database pool, the models and the job runners. Celery's threads hand jobs to that loop
and wait. `app/worker.py` builds one from the server's settings; tests build their own."""

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import Coroutine
from typing import Any

from celery import Celery

from app.core.config import Settings
from app.core.monitoring import instrument_engine
from app.core.storage import LocalFileStorage
from app.core.telemetry import instruments
from app.db.postgres import PostgresDatabase
from app.embeddings.factory import create_embedding_model
from app.evaluation.judge import create_judge
from app.generation.instrumented import InstrumentedProvider
from app.generation.providers import create_llm_provider
from app.jobs.cleanup import clean_up
from app.jobs.dispatch import QUEUES, CeleryDispatcher, JobKind, task_name
from app.jobs.runners import JobRunners
from app.jobs.sweep import sweep
from app.retrieval.rerank import create_reranker

logger = logging.getLogger("knowrix.worker")


class WorkerRuntime:
    """One event loop thread with the database, models and runners of this process."""

    def __init__(self, settings: Settings, celery: Any) -> None:
        self.settings = settings
        self.celery = celery
        self.loop: asyncio.AbstractEventLoop | None = None
        self.runners: JobRunners | None = None
        self.database: PostgresDatabase | None = None
        self.storage: LocalFileStorage | None = None
        self._lock = threading.Lock()
        self._sweeper: asyncio.Future | None = None

    def start(self) -> None:
        with self._lock:
            if self.loop is not None:
                return
            # The selector loop: async psycopg needs it on Windows.
            self.loop = asyncio.SelectorEventLoop()
            threading.Thread(target=self.loop.run_forever, name="knowrix-jobs", daemon=True).start()
            self.database = PostgresDatabase(self.settings)
            instrument_engine(self.database.engine.sync_engine)
            self.storage = LocalFileStorage(self.settings.upload_dir)
            dispatcher = CeleryDispatcher(self.celery, self.database.session_factory)
            self.runners = JobRunners(
                self.database.session_factory,
                self.storage,
                self.settings,
                embedder=create_embedding_model(self.settings),
                reranker=create_reranker(self.settings),
                provider=InstrumentedProvider(create_llm_provider(self.settings)),
                judge=create_judge(self.settings),
                dispatcher=dispatcher,
            )

    def run(self, coroutine: Coroutine[Any, Any, Any]) -> Any:
        """Run a coroutine on the job loop and wait for it (called from Celery's threads)."""
        self.start()
        assert self.loop is not None  # noqa: S101
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result()

    async def run_job(self, kind: JobKind, record_id: uuid.UUID) -> None:
        assert self.runners is not None  # noqa: S101
        await self.runners.run(kind, record_id)

    def start_sweeping(self) -> None:
        self.start()
        assert self.loop is not None  # noqa: S101
        self._sweeper = asyncio.run_coroutine_threadsafe(self._sweep_forever(), self.loop)

    async def _sweep_forever(self) -> None:
        assert self.runners is not None and self.database is not None  # noqa: S101
        last_cleanup = 0.0
        while True:
            self._report_health()
            if self.settings.cleanup_enabled and (
                time.monotonic() - last_cleanup >= self.settings.cleanup_seconds or not last_cleanup
            ):
                last_cleanup = time.monotonic()
                try:
                    await clean_up(self.database.session_factory, self.storage, self.settings)
                except Exception as exc:
                    logger.warning("clean-up failed", extra={"error_type": type(exc).__name__})
            try:
                await sweep(
                    self.database.session_factory,
                    self.settings,
                    self.runners.dispatcher,
                    self.runners.evaluation,
                )
            except Exception as exc:
                logger.warning("sweep failed", extra={"error_type": type(exc).__name__})
            await asyncio.sleep(self.settings.job_sweep_seconds)

    def _report_health(self) -> None:
        """The worker is up, and how many messages wait in each queue (metrics)."""
        gauges = instruments().gauges
        gauges.set("knowrix.worker.up", 1)
        try:
            with self.celery.connection_for_read() as connection:
                client = connection.default_channel.client
                for queue in QUEUES:
                    gauges.set("knowrix.queue.length", int(client.llen(queue)), queue=queue)
        except Exception as exc:
            logger.warning("could not read queue lengths", extra={"error_type": type(exc).__name__})

    def stop(self) -> None:
        if self.loop is None:
            return
        if self._sweeper is not None:
            self._sweeper.cancel()
        if self.database is not None:
            asyncio.run_coroutine_threadsafe(self.database.close(), self.loop).result(timeout=10)
        self.loop.call_soon_threadsafe(self.loop.stop)


def register_tasks(celery: Celery, runtime: WorkerRuntime) -> dict[JobKind, Any]:
    """One task per job kind, `knowrix.<kind>` on the queue of the same name. A task takes
    the record's id and runs it on the runtime's loop."""

    def make(kind: JobKind) -> Any:
        @celery.task(name=task_name(kind))
        def run_job(record_id: str) -> None:
            runtime.run(runtime.run_job(kind, uuid.UUID(record_id)))

        return run_job

    return {kind: make(kind) for kind in JobKind}
