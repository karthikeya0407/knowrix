"""Processing an uploaded version in the background: read its text, save the blocks, and
record how it went on the job, the document and in the audit log.

A run uses its own database sessions, because the upload request that started it is
already finished. Locks are always taken in the same order (document, then job), so a run
and a user's request can never wait for each other forever.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.storage import FileStorage
from app.ingestion.pipeline import ExtractedDocument, extract_document
from app.ingestion.results import IngestionError
from app.models import (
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
    DocumentBlockRepository,
    DocumentRepository,
    DocumentVersionRepository,
    ProcessingJobRepository,
)

logger = logging.getLogger(__name__)

# Messages saved on a failed job. They are shown to the document's owner, so they explain
# what to do and never contain technical details.
MISSING_FILE = "The stored file is missing. Upload the document again."
UNEXPECTED = "The document could not be processed because of an unexpected error. Try again later."
INTERRUPTED = "Processing stopped because the server restarted. Start it again."


@dataclass
class Failure:
    code: str
    message: str


@dataclass
class _Started:
    storage_path: str
    content_type: str


class IngestionRunner:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        storage: FileStorage,
        settings: Settings,
    ) -> None:
        self.session_factory = session_factory
        self.storage = storage
        self.settings = settings

    async def run(self, job_id: uuid.UUID) -> None:
        """Process one queued job. Never raises: every outcome is saved on the job."""
        try:
            started = await self._start(job_id)
            if started is None:
                return
            outcome = await self._extract(job_id, started)
            await self._finish(job_id, outcome)
        except Exception as exc:
            # Usually the database was unreachable. Try once more to mark the job failed;
            # if that fails too, the job is marked failed at the next startup.
            logger.error(
                "ingestion job crashed",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            try:
                await self._finish(job_id, Failure("unexpected", UNEXPECTED))
            except Exception as again:
                logger.error(
                    "could not mark the ingestion job failed",
                    extra={"job_id": str(job_id), "error_type": type(again).__name__},
                )

    async def _start(self, job_id: uuid.UUID) -> _Started | None:
        """Mark the job running and the document processing. None if there is nothing to do."""
        async with self.session_factory() as session:
            found = await _load(session, job_id)
            if found is None:
                return None
            job, version, document = found
            if job.status != JobStatus.QUEUED:
                return None
            job.status = JobStatus.RUNNING
            job.attempts += 1
            job.started_at = datetime.now(UTC)
            job.finished_at = None
            job.error_message = None
            if await _is_latest(session, version):
                document.status = DocumentStatus.PROCESSING
            await session.commit()
            return _Started(version.storage_path, document.content_type)

    async def _extract(self, job_id: uuid.UUID, started: _Started) -> ExtractedDocument | Failure:
        try:
            data = await self.storage.load(started.storage_path)
            # Parsing is CPU work: a worker thread keeps the server answering other requests.
            return await run_in_threadpool(
                extract_document, data, started.content_type, self.settings.ingestion_max_pages
            )
        except IngestionError as exc:
            return Failure(exc.code, exc.message)
        except FileNotFoundError:
            return Failure("missing_file", MISSING_FILE)
        except Exception as exc:
            # Only the error type is logged: messages from parsers can quote document text.
            logger.error(
                "unexpected error while reading a document",
                extra={"job_id": str(job_id), "error_type": type(exc).__name__},
            )
            return Failure("unexpected", UNEXPECTED)

    async def _finish(self, job_id: uuid.UUID, outcome: ExtractedDocument | Failure) -> None:
        async with self.session_factory() as session:
            found = await _load(session, job_id)
            if found is None:
                # The document was deleted while it was being read: nothing to save.
                return
            job, version, document = found
            if job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
                return
            latest = await _is_latest(session, version)
            blocks = DocumentBlockRepository(session)
            audit = AuditEventRepository(session)

            if isinstance(outcome, Failure):
                await blocks.replace(version.id, [])
                version.text_hash = None
                job.status = JobStatus.FAILED
                job.error_message = outcome.message
                if latest:
                    document.status = DocumentStatus.FAILED
                await audit.record(
                    "document.processing_failed",
                    target_type="document",
                    target_id=document.id,
                    details={"version": version.version_number, "reason": outcome.code},
                )
            else:
                await blocks.replace(version.id, _blocks(version.id, outcome))
                metadata = dict(outcome.metadata)
                duplicate_of = await DocumentVersionRepository(session).find_document_with_text(
                    document.owner_id, outcome.text_hash, other_than=document.id
                )
                if duplicate_of is not None:
                    # Same text as another of the owner's documents: kept, but pointed out.
                    metadata["duplicate_of"] = str(duplicate_of)
                version.page_count = outcome.page_count
                version.text_hash = outcome.text_hash
                version.extracted_metadata = metadata
                job.status = JobStatus.SUCCEEDED
                job.error_message = None
                if latest:
                    document.status = DocumentStatus.READY
                await audit.record(
                    "document.processed",
                    target_type="document",
                    target_id=document.id,
                    details={
                        "version": version.version_number,
                        "blocks": len(outcome.blocks),
                        "pages": outcome.page_count,
                        "needs_ocr": bool(metadata.get("needs_ocr")),
                        "duplicate": duplicate_of is not None,
                    },
                )
            job.finished_at = datetime.now(UTC)
            await session.commit()


async def recover_interrupted_jobs(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Mark jobs that were waiting or running when the server stopped as failed.

    Called once at startup: such jobs will never finish, and their documents would otherwise
    say "processing" forever. Returns how many jobs were marked.
    """
    async with session_factory() as session:
        jobs = await ProcessingJobRepository(session).unfinished(JobType.INGESTION)
        versions = DocumentVersionRepository(session)
        documents = DocumentRepository(session)
        for job in jobs:
            job.status = JobStatus.FAILED
            job.error_message = INTERRUPTED
            job.finished_at = datetime.now(UTC)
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
