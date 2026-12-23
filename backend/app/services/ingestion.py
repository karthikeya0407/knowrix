"""Processing an uploaded version in the background, in two jobs (Phase 15, TD-086):

1. **ingestion**: read the file's text, split it into chunks, save blocks and chunks, then
   queue the embedding job. The document stays `processing`.
2. **embedding**: turn every chunk into a vector and save them; the document becomes `ready`.

Each job claims its row under a lock, writes a heartbeat while it runs, and records how it
went on the job, the document and in the audit log. A temporary failure (database, model,
unexpected error) is tried again later with a growing wait, up to `KNOWRIX_JOB_MAX_ATTEMPTS`;
a file that cannot be read fails at once. A job given up on after a temporary failure is
"dead-lettered" for an administrator to look at. Nothing half-done is kept: a failed document
has no chunks without vectors.

Running a job twice is harmless: a job that is running (with a recent heartbeat) or finished
is skipped. A running job whose heartbeat stopped (its worker died) is taken over.

Locks are always taken in the same order (document, then job), so a job and a user's request
can never wait for each other forever.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chunking.config import ChunkingConfig
from app.chunking.engine import SourceBlock, TextChunk, chunk_blocks
from app.chunking.tokens import ApproximateTokenCounter, TokenCounter
from app.core.config import Settings
from app.core.storage import FileStorage
from app.core.telemetry import instruments, step
from app.embeddings.base import ChunkingEmbedder, EmbeddingError, EmbeddingModel, EmbeddingSpec
from app.embeddings.validation import validate_vectors
from app.ingestion.pipeline import ExtractedDocument, extract_document
from app.ingestion.results import IngestionError
from app.jobs.dispatch import JobDispatcher, JobKind
from app.jobs.lifecycle import heartbeat, is_abandoned, now, retry_delay, started_too_early
from app.models import (
    Chunk,
    Document,
    DocumentBlock,
    DocumentStatus,
    DocumentVersion,
    JobStatus,
    JobType,
    ProcessingJob,
)
from app.repositories.audit import AuditEventRepository
from app.repositories.documents import (
    ChunkRepository,
    DocumentBlockRepository,
    DocumentRepository,
    DocumentVersionRepository,
    ProcessingJobRepository,
)
from app.repositories.embeddings import EmbeddingRepository

logger = logging.getLogger(__name__)

# Messages saved on a failed job. They are shown to the document's owner, so they explain
# what to do and never contain technical details.
MISSING_FILE = "The stored file is missing. Upload the document again."
UNEXPECTED = "The document could not be processed because of an unexpected error. Try again later."
INTERRUPTED = "Processing stopped because the server restarted. Start it again."
EMBEDDING_FAILED = (
    "The document's text was read, but it could not be prepared for search. Try again later."
)
TIME_LIMIT = (
    "Processing took too long and was stopped. Split the document into smaller files or "
    "upload a simpler version."
)
# Failure codes worth another try: the file itself is fine. A time limit is not: the same
# file would take as long again.
TEMPORARY = frozenset({"embedding_failed", "unexpected", "interrupted"})


@dataclass
class Failure:
    code: str
    message: str


@dataclass
class _Claimed:
    storage_path: str
    content_type: str
    version_id: uuid.UUID


@dataclass
class _Read:
    extracted: ExtractedDocument
    chunks: list[TextChunk]


@dataclass
class _Embedded:
    spec: EmbeddingSpec
    chunk_ids: list[uuid.UUID]
    # One vector per chunk (same order), already checked and scaled to length 1.
    vectors: list[list[float]]
    # Chunks longer than the model's input limit: the model only saw their beginning.
    truncated: int


class _DocumentJobRunner:
    """The lifecycle both document jobs share; subclasses do the work and save the result."""

    job_type: JobType
    kind: JobKind

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        storage: FileStorage,
        settings: Settings,
        embedder: EmbeddingModel,
        dispatcher: JobDispatcher | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.storage = storage
        self.settings = settings
        # One model per process (loading it takes seconds), shared by every run.
        self.embedder = embedder
        self.dispatcher = dispatcher
        self.chunking = settings.chunking_config()
        self.counter = ApproximateTokenCounter()

    async def run(self, job_id: uuid.UUID) -> None:
        """Run one job if it is due. Never raises: every outcome is saved on the job."""
        try:
            claimed = await self._claim(job_id)
            if claimed is None:
                return
            async with heartbeat(
                self.session_factory, ProcessingJob, job_id, self.settings.job_heartbeat_seconds
            ):
                with step(
                    f"job.{self.kind.value}",
                    f"job.{self.kind.value}",
                    **{
                        "knowrix.job.id": str(job_id),
                        "knowrix.document_version.id": str(claimed.version_id),
                    },
                ):
                    outcome = await self._work_within_limit(job_id, claimed)
            await self._finish(job_id, outcome)
        except Exception as exc:
            # Usually the database was unreachable. Try once more to record the failure; if
            # that fails too, the sweep finds the job by its stopped heartbeat.
            logger.error(
                "processing job crashed",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            try:
                await self._finish(job_id, Failure("unexpected", UNEXPECTED))
            except Exception as again:
                logger.error(
                    "could not record the processing job's failure",
                    extra={"job_id": str(job_id), "error_type": type(again).__name__},
                )

    async def _work_within_limit(self, job_id: uuid.UUID, claimed: _Claimed) -> Any:
        try:
            return await asyncio.wait_for(
                self._work(job_id, claimed), timeout=self.settings.job_time_limit_seconds
            )
        except TimeoutError:
            logger.error(
                "processing job reached its time limit",
                extra={"job_id": str(job_id), "seconds": self.settings.job_time_limit_seconds},
            )
            return Failure("time_limit", TIME_LIMIT)

    async def _claim(self, job_id: uuid.UUID) -> _Claimed | None:
        """Mark the job running and the document processing. None if there is nothing to do:
        the job is finished, running elsewhere, or not due yet."""
        async with self.session_factory() as session:
            found = await _load(session, job_id)
            if found is None:
                return None
            job, version, document = found
            if job.job_type != self.job_type:
                return None
            if job.status == JobStatus.RUNNING:
                if not is_abandoned(job.heartbeat_at, job.started_at, self.settings):
                    return None  # another worker has it: a duplicate message
                if job.attempts >= self.settings.job_max_attempts:
                    await session.commit()
                    await self._finish(job_id, Failure("interrupted", INTERRUPTED), final=True)
                    return None
                logger.warning(
                    "taking over an abandoned processing job",
                    extra={"job_id": str(job_id), "attempts": job.attempts},
                )
            elif job.status != JobStatus.QUEUED or started_too_early(job.next_attempt_at):
                return None
            job.status = JobStatus.RUNNING
            job.attempts += 1
            job.started_at = job.heartbeat_at = now()
            job.next_attempt_at = job.finished_at = None
            job.error_message = job.error_code = None
            if await _is_latest(session, version):
                document.status = DocumentStatus.PROCESSING
            await session.commit()
            return _Claimed(version.storage_path, document.content_type, version.id)

    async def _work(self, job_id: uuid.UUID, claimed: _Claimed) -> Any:
        raise NotImplementedError

    async def _succeed(
        self,
        session: AsyncSession,
        job: ProcessingJob,
        version: DocumentVersion,
        document: Document,
        latest: bool,
        outcome: Any,
    ) -> JobKind | None:
        """Save the result. May return a job kind to queue next for this version."""
        raise NotImplementedError

    async def _finish(self, job_id: uuid.UUID, outcome: Any, *, final: bool = False) -> None:
        follow_up: tuple[JobKind, uuid.UUID, float] | None = None
        async with self.session_factory() as session:
            found = await _load(session, job_id)
            if found is None:
                # The document was deleted while it was being processed: nothing to save.
                return
            job, version, document = found
            if job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
                return
            latest = await _is_latest(session, version)
            job.finished_at = now()
            job.heartbeat_at = None
            if not isinstance(outcome, Failure):
                next_kind = await self._succeed(session, job, version, document, latest, outcome)
                job.status = JobStatus.SUCCEEDED
                job.error_message = job.error_code = None
                if next_kind is not None:
                    created = await ProcessingJobRepository(session).add(
                        new_job(version.id, JobType(next_kind.value))
                    )
                    follow_up = (next_kind, created.id, 0.0)
                outcome_label = "succeeded"
            elif self._retry(outcome, job, final):
                delay = retry_delay(self.settings, job.attempts)
                job.status = JobStatus.QUEUED
                job.error_code, job.error_message = outcome.code, outcome.message
                job.next_attempt_at = now() + timedelta(seconds=delay)
                follow_up = (self.kind, job.id, delay)
                outcome_label = "retried"
                logger.warning(
                    "processing job will be tried again",
                    extra={
                        "job_id": str(job.id),
                        "reason": outcome.code,
                        "attempts": job.attempts,
                        "delay_s": delay,
                    },
                )
            else:
                await _clear(session, version)
                job.status = JobStatus.FAILED
                job.error_code, job.error_message = outcome.code, outcome.message
                outcome_label = "failed"
                if outcome.code in TEMPORARY:
                    # Not the file's fault, and every try was used: an operator should look.
                    job.dead_lettered_at = now()
                    outcome_label = "dead_lettered"
                if latest:
                    document.status = DocumentStatus.FAILED
                await AuditEventRepository(session).record(
                    "document.processing_failed",
                    target_type="document",
                    target_id=document.id,
                    details={"version": version.version_number, "reason": outcome.code},
                )
            await session.commit()
        instruments().jobs.add(1, {"kind": self.kind.value, "outcome": outcome_label})
        if follow_up is not None and self.dispatcher is not None:
            kind, record_id, delay = follow_up
            await self.dispatcher.submit(kind, record_id, countdown=delay)

    def _retry(self, failure: Failure, job: ProcessingJob, final: bool) -> bool:
        return (
            not final
            and failure.code in TEMPORARY
            and self.dispatcher is not None
            and self.dispatcher.retries
            and job.attempts < self.settings.job_max_attempts
        )


class IngestionRunner(_DocumentJobRunner):
    job_type = JobType.INGESTION
    kind = JobKind.INGESTION

    async def _work(self, job_id: uuid.UUID, claimed: _Claimed) -> _Read | Failure:
        try:
            data = await self.storage.load(claimed.storage_path)
            # Parsing and chunking are CPU work: a worker thread keeps the loop answering.
            return await run_in_threadpool(
                _read_and_chunk,
                data,
                claimed.content_type,
                self.settings.ingestion_max_pages,
                self.chunking,
                self.counter,
                self.embedder,
            )
        except IngestionError as exc:
            return Failure(exc.code, exc.message)
        except FileNotFoundError:
            return Failure("missing_file", MISSING_FILE)
        except EmbeddingError as exc:  # semantic chunking uses the model
            logger.error(
                "the embedding model failed while chunking a document",
                extra={"job_id": str(job_id), "error_type": type(exc.__cause__ or exc).__name__},
            )
            return Failure("embedding_failed", EMBEDDING_FAILED)
        except Exception as exc:
            # Only the error type is logged: messages from parsers can quote document text.
            logger.error(
                "unexpected error while reading or chunking a document",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            return Failure("unexpected", UNEXPECTED)

    async def _succeed(self, session, job, version, document, latest, outcome: _Read):
        extracted = outcome.extracted
        rows = _chunks(version.id, outcome.chunks)
        # Replacing the chunks also removes their old vectors (ON DELETE CASCADE).
        await ChunkRepository(session).replace(version.id, rows)
        await DocumentBlockRepository(session).replace(version.id, _blocks(version.id, extracted))
        metadata = dict(extracted.metadata)
        metadata["chunk_count"] = len(outcome.chunks)
        metadata["chunking"] = self.chunking.describe(self.counter.name)
        duplicate_of = await DocumentVersionRepository(session).find_document_with_text(
            document.owner_id, extracted.text_hash, other_than=document.id
        )
        if duplicate_of is not None:
            # Same text as another of the owner's documents: kept, but pointed out.
            metadata["duplicate_of"] = str(duplicate_of)
        version.page_count = extracted.page_count
        version.text_hash = extracted.text_hash
        version.extracted_metadata = metadata
        # The document becomes ready only once every chunk has its vector.
        return JobKind.EMBEDDING


class EmbeddingRunner(_DocumentJobRunner):
    job_type = JobType.EMBEDDING
    kind = JobKind.EMBEDDING

    async def _work(self, job_id: uuid.UUID, claimed: _Claimed) -> _Embedded | Failure:
        async with self.session_factory() as session:
            rows = list(
                await session.execute(
                    select(Chunk.id, Chunk.content)
                    .where(Chunk.document_version_id == claimed.version_id)
                    .order_by(Chunk.chunk_index)
                )
            )
        model = getattr(self.embedder, "name", "unknown")
        try:
            with step(
                "embedding.documents",
                f"embeddings {model}",
                **{
                    "gen_ai.operation.name": "embeddings",
                    "gen_ai.request.model": model,
                    "knowrix.chunks": len(rows),
                },
            ):
                return await run_in_threadpool(_embed, self.embedder, rows)
        except EmbeddingError as exc:
            logger.error(
                "could not embed a document's chunks",
                extra={"job_id": str(job_id), "error_type": type(exc.__cause__ or exc).__name__},
            )
            return Failure("embedding_failed", EMBEDDING_FAILED)
        except Exception as exc:
            logger.error(
                "unexpected error while embedding a document",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            return Failure("unexpected", UNEXPECTED)

    async def _succeed(self, session, job, version, document, latest, outcome: _Embedded):
        await EmbeddingRepository(session).add_for_chunks(
            outcome.spec, outcome.chunk_ids, outcome.vectors
        )
        metadata = dict(version.extracted_metadata or {})
        metadata["embedding"] = outcome.spec.describe() | {
            "chunks": len(outcome.vectors),
            "truncated": outcome.truncated,
        }
        version.extracted_metadata = metadata
        if latest:
            document.status = DocumentStatus.READY
        blocks = await session.scalar(
            select(func.count(DocumentBlock.id)).where(
                DocumentBlock.document_version_id == version.id
            )
        )
        await AuditEventRepository(session).record(
            "document.processed",
            target_type="document",
            target_id=document.id,
            details={
                "version": version.version_number,
                "blocks": blocks or 0,
                "chunks": metadata.get("chunk_count", len(outcome.chunk_ids)),
                "embedded": len(outcome.vectors),
                "pages": version.page_count,
                "needs_ocr": bool(metadata.get("needs_ocr")),
                "duplicate": "duplicate_of" in metadata,
            },
        )
        return None


def new_job(version_id: uuid.UUID, job_type: JobType = JobType.INGESTION) -> ProcessingJob:
    return ProcessingJob(
        document_version_id=version_id, job_type=job_type, status=JobStatus.QUEUED, attempts=0
    )


async def recover_interrupted_jobs(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Inline mode only (jobs run inside the API): mark jobs that were waiting or running
    when the server stopped as failed. Called once at startup. Returns how many."""
    async with session_factory() as session:
        repository = ProcessingJobRepository(session)
        jobs = await repository.unfinished(JobType.INGESTION) + await repository.unfinished(
            JobType.EMBEDDING
        )
        versions = DocumentVersionRepository(session)
        documents = DocumentRepository(session)
        for job in jobs:
            job.status = JobStatus.FAILED
            job.error_code, job.error_message = "interrupted", INTERRUPTED
            job.finished_at = now()
            version = await versions.get(job.document_version_id)
            if version is not None and await _is_latest(session, version):
                document = await documents.get(version.document_id)
                if document is not None:
                    document.status = DocumentStatus.FAILED
        await session.commit()
        return len(jobs)


async def _load(
    session: AsyncSession, job_id: uuid.UUID
) -> tuple[ProcessingJob, DocumentVersion, Document] | None:
    """The job, its version and its document, locked (document first, then job)."""
    jobs = ProcessingJobRepository(session)
    job = await jobs.get(job_id)
    if job is None:
        return None
    version = await DocumentVersionRepository(session).get(job.document_version_id)
    if version is None:
        return None
    document = await DocumentRepository(session).get_visible(
        version.document_id, None, for_update=True
    )
    job = await jobs.get_for_update(job_id)
    if document is None or job is None:
        return None
    return job, version, document


async def _is_latest(session: AsyncSession, version: DocumentVersion) -> bool:
    """The document's status follows its newest version only."""
    newest = await DocumentVersionRepository(session).latest_number(version.document_id)
    return version.version_number == newest


async def _clear(session: AsyncSession, version: DocumentVersion) -> None:
    """Remove what a failed run left: chunks (and their vectors) and blocks."""
    await ChunkRepository(session).replace(version.id, [])
    await DocumentBlockRepository(session).replace(version.id, [])
    version.text_hash = None


def _read_and_chunk(
    data: bytes,
    content_type: str,
    max_pages: int,
    config: ChunkingConfig,
    counter: TokenCounter,
    embedder: EmbeddingModel,
) -> _Read:
    """Read a file's text and split it into chunks. Raises IngestionError for unreadable
    files and EmbeddingError if semantic chunking cannot use the model."""
    extracted = extract_document(data, content_type, max_pages)
    sources = [
        SourceBlock(
            kind=str(positioned.block.kind),
            text=positioned.block.text,
            start_char=positioned.start_char,
            page_number=positioned.block.page_number,
            section=positioned.block.section,
        )
        for positioned in extracted.blocks
    ]
    # The semantic strategy finds topic changes with the same model that embeds the chunks.
    return _Read(extracted, chunk_blocks(sources, config, counter, ChunkingEmbedder(embedder)))


def _embed(embedder: EmbeddingModel, rows: list) -> _Embedded:
    spec = embedder.spec()
    texts = [content for _, content in rows]
    vectors = validate_vectors(embedder.embed_documents(texts), len(texts), spec.dimensions)
    truncated = sum(1 for tokens in embedder.count_tokens(texts) if tokens > embedder.max_tokens)
    return _Embedded(spec, [chunk_id for chunk_id, _ in rows], vectors, truncated)


def _chunks(version_id: uuid.UUID, chunks: list[TextChunk]) -> list[Chunk]:
    return [
        Chunk(
            document_version_id=version_id,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            token_count=chunk.token_count,
            page_number=chunk.page_number,
            start_char=chunk.start_char,
            end_char=chunk.end_char,
            chunk_metadata=chunk.metadata,
        )
        for chunk in chunks
    ]


def _blocks(version_id: uuid.UUID, extracted: ExtractedDocument) -> list[DocumentBlock]:
    return [
        DocumentBlock(
            document_version_id=version_id,
            block_index=index,
            kind=positioned.block.kind,
            text=positioned.block.text,
            page_number=positioned.block.page_number,
            section=positioned.block.section,
            start_char=positioned.start_char,
            end_char=positioned.end_char,
        )
        for index, positioned in enumerate(extracted.blocks)
    ]
