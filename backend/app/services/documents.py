"""Uploading, listing, reading, processing, chunking, embedding status and deleting documents,
limited to what the caller may see."""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any, BinaryIO

from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.chunking.config import ChunkingConfig, ChunkingStrategy
from app.chunking.embeddings import Embedder
from app.chunking.engine import SourceBlock, TextChunk, chunk_blocks
from app.chunking.metrics import ChunkMetrics, measure
from app.chunking.tokens import ApproximateTokenCounter, TokenCounter
from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    InvalidFileError,
    NotFoundError,
    QuotaExceededError,
)
from app.core.files import STORED_EXTENSIONS, CheckedFile, check_file
from app.core.storage import FileStorage
from app.embeddings.base import ChunkingEmbedder, EmbeddingModel
from app.models import (
    Chunk,
    Document,
    DocumentBlock,
    DocumentStatus,
    DocumentVersion,
    JobStatus,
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
from app.repositories.embeddings import EmbeddingRepository, StoredModel
from app.services.ingestion import new_job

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
    # The newest version's jobs, oldest first (Phase 15).
    jobs: list[ProcessingJob] = field(default_factory=list)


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
class DocumentEmbeddings:
    document_id: uuid.UUID
    version_number: int
    # The model new documents are embedded with now (name, version, dimensions).
    current_model: dict[str, Any]
    chunk_count: int
    # Chunks with a vector from the current model; search uses only those.
    embedded_count: int
    # What the last processing run recorded (truncated chunks etc.); None before Phase 7.
    embedding: dict[str, Any] | None
    # Every model version that has vectors for this version, with counts.
    models: list[StoredModel]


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
        self,
        session: AsyncSession,
        settings: Settings,
        storage: FileStorage,
        user: User,
        embedder: EmbeddingModel | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage
        self.user = user
        # Needed for the embedding status and for previews with the semantic strategy.
        self.embedder = embedder
        # None means "any owner". Someone else's document is reported as not found (404),
        # so nobody can find out that it exists.
        self.owner_filter = None if user.role.name == ADMIN_ROLE else user.id
        self.documents = DocumentRepository(session)
        self.versions = DocumentVersionRepository(session)
        self.jobs = ProcessingJobRepository(session)
        self.blocks = DocumentBlockRepository(session)
        self.chunks = ChunkRepository(session)
        self.embeddings = EmbeddingRepository(session)
        self.audit = AuditEventRepository(session)

    async def upload(self, upload: UploadFile, title: str | None) -> tuple[Document, uuid.UUID]:
        """Create a new document whose first version is the uploaded file.

        Returns the document and the ID of its queued processing job, which the caller starts.
        """
        checked = await self._check(upload)
        await self._check_quota(checked.size)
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
        await self._check_quota(checked.size)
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
        version = await self.versions.latest(document.id)
        jobs = await self.jobs.for_version(version.id) if version is not None else []
        error = None
        failed = [job for job in jobs if job.status == JobStatus.FAILED and job.finished_at]
        if document.status == DocumentStatus.FAILED and failed:
            error = max(failed, key=lambda job: job.finished_at).error_message
        return ProcessingStatus(document.id, document.status, document.updated_at, error, jobs)

    async def process_again(self, document_id: uuid.UUID) -> tuple[ProcessingStatus, uuid.UUID]:
        """Queue the newest version to be processed again, e.g. after a failure.

        Returns the new status and the ID of the queued job, which the caller starts.
        """
        document = await self._get(document_id, for_update=True)
        version = await self._latest_version(document)
        jobs = await self.jobs.for_version(version.id)
        if any(job.status in (JobStatus.QUEUED, JobStatus.RUNNING) for job in jobs):
            raise ConflictError("The document is already being processed.")
        # A new job, with its own tries; the failed ones stay as history. A dead letter of
        # this version is now being dealt with.
        for old in jobs:
            old.dead_lettered_at = None
        job = await self.jobs.add(new_job(version.id))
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
        # Semantic previews find topic changes with the real model, as processing does.
        embedder = (
            ChunkingEmbedder(self.embedder)
            if self.embedder is not None and config.strategy == ChunkingStrategy.SEMANTIC
            else None
        )
        chunks, metrics = await run_in_threadpool(
            _chunk_and_measure, sources, config, counter, embedder
        )
        return ChunkPreview(
            document_id=document.id,
            version_number=version.version_number,
            chunking=config.describe(counter.name),
            metrics=metrics,
            total=len(chunks),
            chunks=chunks[offset : offset + limit],
        )

    async def get_embeddings(self, document_id: uuid.UUID) -> DocumentEmbeddings:
        """How many of the newest version's chunks have vectors, and from which models."""
        if self.embedder is None:  # every endpoint passes the app's model
            raise RuntimeError("DocumentService needs the embedding model for this")
        document, version = await self._ready_version(document_id)
        # Loading the model (only the first time) can take seconds: not on the event loop.
        spec = await run_in_threadpool(self.embedder.spec)
        models = await self.embeddings.models_for_version(version.id)
        embedded = next(
            (m.count for m in models if (m.name, m.version) == (spec.name, spec.version)), 0
        )
        return DocumentEmbeddings(
            document_id=document.id,
            version_number=version.version_number,
            current_model=spec.describe(),
            chunk_count=await self.chunks.count_for_version(version.id),
            embedded_count=embedded,
            embedding=version.extracted_metadata.get("embedding"),
            models=models,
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

    async def _check_quota(self, size: int) -> None:
        """Refuse a file that would take the user over their storage quota (Phase 16), or
        the server over its total, so many accounts cannot fill the disk."""
        quota = self.settings.storage_quota_bytes
        if quota and await self.versions.bytes_used(self.user.id) + size > quota:
            raise QuotaExceededError(
                f"Your storage is full (quota {quota / 1024**2:.0f} MB, every version counts). "
                "Delete documents you no longer need."
            )
        total = self.settings.storage_total_quota_bytes
        if total and await self.versions.bytes_used_by_everyone() + size > total:
            raise QuotaExceededError(
                "This Knowrix's storage is full. Delete documents you no longer need, or ask "
                "its owner for more room."
            )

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
            job = await self.jobs.add(new_job(version.id))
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
    sources: list[SourceBlock],
    config: ChunkingConfig,
    counter: TokenCounter,
    embedder: Embedder | None,
) -> tuple[list[TextChunk], ChunkMetrics]:
    chunks = chunk_blocks(sources, config, counter, embedder)
    return chunks, measure(sources, chunks, config, counter)
