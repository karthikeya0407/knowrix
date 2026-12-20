"""Uploading, listing, reading, processing, chunking and deleting documents, limited to what
the caller may see."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any, BinaryIO

from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.chunking.config import ChunkingConfig
from app.chunking.engine import SourceBlock, TextChunk, chunk_blocks
from app.chunking.metrics import ChunkMetrics, measure
from app.chunking.tokens import ApproximateTokenCounter, TokenCounter
from app.core.config import Settings
from app.core.exceptions import ConflictError, InvalidFileError, NotFoundError
from app.core.files import STORED_EXTENSIONS, CheckedFile, check_file
from app.core.storage import FileStorage
from app.models import (
    Chunk,
    Document,
    DocumentBlock,
    DocumentStatus,
    DocumentVersion,
    JobStatus,
    JobType,
    ProcessingJob,
    User,
)
from app.repositories.audit import AuditEventRepository
from app.repositories.documents import (
    ChunkRepository,
    DocumentBlockRepository,
    DocumentRepository,
    DocumentVersionRepository,
    ProcessingJobRepository,
)

logger = logging.getLogger(__name__)

# Administrators may see and delete every document; everyone else only their own.
ADMIN_ROLE = "administrator"

NOT_FOUND = "Document not found."


@dataclass
class ProcessingStatus:
    id: uuid.UUID
    status: DocumentStatus
    updated_at: datetime
    # Why processing failed, in words the owner can act on. None unless the status is failed.
    processing_error: str | None


@dataclass
class DocumentContent:
    document_id: uuid.UUID
    version_number: int
    page_count: int | None
    metadata: dict[str, Any]
    total: int
    blocks: list[DocumentBlock]


@dataclass
class DocumentChunks:
    document_id: uuid.UUID
    version_number: int
    # How the chunks were made; None for versions processed before chunking existed.
    chunking: dict[str, Any] | None
    total: int
    chunks: list[Chunk]


@dataclass
class ChunkPreview:
    document_id: uuid.UUID
    version_number: int
    chunking: dict[str, Any]
    metrics: ChunkMetrics
    total: int
    chunks: list[TextChunk]


class DocumentService:
    def __init__(
        self, session: AsyncSession, settings: Settings, storage: FileStorage, user: User
    ) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage
        self.user = user
        # None means "any owner". Someone else's document is reported as not found (404),
        # so nobody can find out that it exists.
        self.owner_filter = None if user.role.name == ADMIN_ROLE else user.id
        self.documents = DocumentRepository(session)
        self.versions = DocumentVersionRepository(session)
        self.jobs = ProcessingJobRepository(session)
        self.blocks = DocumentBlockRepository(session)
        self.chunks = ChunkRepository(session)
        self.audit = AuditEventRepository(session)

    async def upload(self, upload: UploadFile, title: str | None) -> tuple[Document, uuid.UUID]:
        """Create a new document whose first version is the uploaded file.

        Returns the document and the ID of its queued processing job, which the caller starts.
        """
        checked = await self._check(upload)
        document = await self.documents.add(
            Document(
                owner_id=self.user.id,
                title=title or PurePosixPath(checked.filename).stem or checked.filename,
                original_filename=checked.filename,
                content_type=checked.content_type,
            )
        )
        job_id = await self._store_and_commit(
            document, checked, upload.file, 1, "document.uploaded"
        )
        return await self.get(document.id), job_id

    async def add_version(
        self, document_id: uuid.UUID, upload: UploadFile
    ) -> tuple[Document, uuid.UUID]:
        """Add a newer file to an existing document. It must be the same type of file.

        Returns the document and the ID of the new version's queued processing job.
        """
        document = await self._get(document_id, for_update=True)
        checked = await self._check(upload)
        if checked.content_type != document.content_type:
            raise InvalidFileError("A new version must be the same type of file as the document.")
        if await self.versions.get_by_hash(document.id, checked.sha256) is not None:
            raise ConflictError("This file is already stored for this document.")

        version_number = await self.versions.latest_number(document.id) + 1
        document.original_filename = checked.filename
        # New content has not been processed yet.
        document.status = DocumentStatus.UPLOADED
        job_id = await self._store_and_commit(
            document, checked, upload.file, version_number, "document.version_added"
        )
        return await self.get(document.id), job_id

    async def get(self, document_id: uuid.UUID) -> Document:
        """One document with all its versions."""
        return await self._get(document_id, with_versions=True)

    async def get_status(self, document_id: uuid.UUID) -> ProcessingStatus:
        """The processing status, and the reason when processing failed."""
        document = await self._get(document_id)
        error = None
        if document.status == DocumentStatus.FAILED:
            job = await self._latest_job(document)
            error = job.error_message if job is not None else None
        return ProcessingStatus(document.id, document.status, document.updated_at, error)

    async def process_again(self, document_id: uuid.UUID) -> tuple[ProcessingStatus, uuid.UUID]:
        """Queue the newest version to be processed again, e.g. after a failure.

        Returns the new status and the ID of the queued job, which the caller starts.
        """
        document = await self._get(document_id, for_update=True)
        version = await self._latest_version(document)
        job = await self.jobs.latest_for_version(version.id, JobType.INGESTION)
        if job is not None and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
            raise ConflictError("The document is already being processed.")
        if job is None:
            job = await self.jobs.add(_new_job(version.id))
        else:
            # The same job is tried again, so `attempts` counts every try.
            job.status = JobStatus.QUEUED
            job.error_message = None
        document.status = DocumentStatus.UPLOADED
        await self.audit.record(
            "document.processing_requested",
            actor_id=self.user.id,
            target_type="document",
            target_id=document.id,
            details={"version": version.version_number},
        )
        await self.session.commit()
        # Read again: the database has just changed updated_at.
        return await self.get_status(document.id), job.id

    async def get_content(self, document_id: uuid.UUID, limit: int, offset: int) -> DocumentContent:
        """One page of the newest version's text blocks. The document must be ready."""
        document, version = await self._ready_version(document_id)
        return DocumentContent(
            document_id=document.id,
            version_number=version.version_number,
            page_count=version.page_count,
            metadata=version.extracted_metadata,
            total=await self.blocks.count_for_version(version.id),
            blocks=await self.blocks.list_for_version(version.id, limit, offset),
        )

    async def get_chunks(self, document_id: uuid.UUID, limit: int, offset: int) -> DocumentChunks:
        """One page of the newest version's chunks. The document must be ready."""
        document, version = await self._ready_version(document_id)
        return DocumentChunks(
            document_id=document.id,
            version_number=version.version_number,
            chunking=version.extracted_metadata.get("chunking"),
            total=await self.chunks.count_for_version(version.id),
            chunks=await self.chunks.list_for_version(version.id, limit, offset),
        )

    async def preview_chunks(
        self, document_id: uuid.UUID, config: ChunkingConfig, limit: int, offset: int
    ) -> ChunkPreview:
        """Chunk the newest version again with other settings, and measure the result.

        Nothing is saved: this is for comparing settings on a real document.
        """
        document, version = await self._ready_version(document_id)
        rows = await self.blocks.all_for_version(version.id)
        sources = [
            SourceBlock(str(row.kind), row.text, row.start_char, row.page_number, row.section)
            for row in rows
        ]
        counter = ApproximateTokenCounter()
        chunks, metrics = await run_in_threadpool(_chunk_and_measure, sources, config, counter)
        return ChunkPreview(
            document_id=document.id,
            version_number=version.version_number,
            chunking=config.describe(counter.name),
            metrics=metrics,
            total=len(chunks),
            chunks=chunks[offset : offset + limit],
        )

    async def list_documents(self, limit: int, offset: int) -> tuple[list[Document], int]:
        """One page of documents (newest first) and the total number of documents."""
        items = await self.documents.list_visible(self.owner_filter, limit, offset)
        total = await self.documents.count_visible(self.owner_filter)
        return items, total

    async def delete(self, document_id: uuid.UUID) -> None:
        """Delete a document, its versions and their files."""
        document = await self._get(document_id, for_update=True)
        keys = await self.versions.storage_paths(document.id)
        await self.documents.delete(document)
        await self.audit.record(
            "document.deleted",
            actor_id=self.user.id,
            target_type="document",
            target_id=document.id,
            details={"versions": len(keys)},
        )
        await self.session.commit()

        # Files are removed after the commit: if this fails, an unused file is left behind,
        # never a document whose file is missing.
        for key in keys:
            try:
                await self.storage.delete(key)
            except OSError:
                logger.warning("could not delete a stored file", extra={"key": key})

    async def _get(
        self, document_id: uuid.UUID, *, with_versions: bool = False, for_update: bool = False
    ) -> Document:
        document = await self.documents.get_visible(
            document_id, self.owner_filter, with_versions=with_versions, for_update=for_update
        )
        if document is None:
            raise NotFoundError(NOT_FOUND)
        return document

    async def _ready_version(self, document_id: uuid.UUID) -> tuple[Document, DocumentVersion]:
        """The document and its newest version, whose text has been read (409 otherwise)."""
        document = await self._get(document_id)
        if document.status != DocumentStatus.READY:
            raise ConflictError(
                f"The document's text is not available: its status is {document.status}."
            )
        return document, await self._latest_version(document)

    async def _latest_version(self, document: Document) -> DocumentVersion:
        version = await self.versions.latest(document.id)
        if version is None:  # every document is created with a version; never expected
            raise NotFoundError(NOT_FOUND)
        return version

    async def _latest_job(self, document: Document) -> ProcessingJob | None:
        version = await self.versions.latest(document.id)
        if version is None:
            return None
        return await self.jobs.latest_for_version(version.id, JobType.INGESTION)

    async def _check(self, upload: UploadFile) -> CheckedFile:
        # Reading and hashing the whole file runs in a worker thread, not on the event loop.
        return await run_in_threadpool(
            check_file, upload.filename, upload.file, self.settings.max_upload_bytes
        )

    async def _store_and_commit(
        self,
        document: Document,
        checked: CheckedFile,
        file: BinaryIO,
        version_number: int,
        action: str,
    ) -> uuid.UUID:
        """Save the file, record the version, its processing job and the audit event, then
        commit. Returns the job's ID.

        If anything fails after the file was saved, the file is removed again, so the folder
        never fills up with files that no document points to.
        """
        key = f"{document.id}/{uuid.uuid4().hex}{STORED_EXTENSIONS[checked.content_type]}"
        await self.storage.save(key, file)
        try:
            version = await self.versions.add(
                DocumentVersion(
                    document_id=document.id,
                    version_number=version_number,
                    content_hash=checked.sha256,
                    file_size_bytes=checked.size,
                    storage_path=key,
                )
            )
            job = await self.jobs.add(_new_job(version.id))
            await self.audit.record(
                action,
                actor_id=self.user.id,
                target_type="document",
                target_id=document.id,
                details={"version": version_number},
            )
            await self.session.commit()
        except BaseException:
            await self.storage.delete(key)
            raise
        return job.id


def _chunk_and_measure(
    sources: list[SourceBlock], config: ChunkingConfig, counter: TokenCounter
) -> tuple[list[TextChunk], ChunkMetrics]:
    chunks = chunk_blocks(sources, config, counter)
    return chunks, measure(sources, chunks, config, counter)


def _new_job(version_id: uuid.UUID) -> ProcessingJob:
    return ProcessingJob(
        document_version_id=version_id,
        job_type=JobType.INGESTION,
        status=JobStatus.QUEUED,
        attempts=0,
    )
