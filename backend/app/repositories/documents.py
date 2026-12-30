"""Database access for documents, their versions, text blocks, chunks and processing jobs.

Every query that finds documents takes `owner_id`: only that user's documents are visible.
`owner_id=None` means "every owner" and is only passed for administrators.
"""

import uuid

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import selectinload

from app.models import (
    Chunk,
    Document,
    DocumentBlock,
    DocumentVersion,
    JobStatus,
    JobType,
    ProcessingJob,
)
from app.repositories.base import Repository


def _visible_to(query: Select, owner_id: uuid.UUID | None) -> Select:
    """Limit a query to one owner's documents (or to none, for administrators)."""
    return query if owner_id is None else query.where(Document.owner_id == owner_id)


class DocumentRepository(Repository[Document]):
    model = Document

    async def get_visible(
        self,
        document_id: uuid.UUID,
        owner_id: uuid.UUID | None,
        *,
        with_versions: bool = False,
        for_update: bool = False,
    ) -> Document | None:
        """The document, or None if it does not exist or belongs to someone else."""
        query = _visible_to(select(Document).where(Document.id == document_id), owner_id)
        if with_versions:
            query = query.options(selectinload(Document.versions))
        if for_update:
            # Lock the row: two uploads to one document cannot pick the same version number.
            query = query.with_for_update()
        # Always load fresh values, even if this document is already in the session.
        return await self.session.scalar(query.execution_options(populate_existing=True))

    async def list_visible(
        self, owner_id: uuid.UUID | None, limit: int, offset: int
    ) -> list[Document]:
        """One page of documents, newest first."""
        query = (
            _visible_to(select(Document), owner_id)
            .order_by(Document.created_at.desc(), Document.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def count_visible(self, owner_id: uuid.UUID | None) -> int:
        query = _visible_to(select(func.count()).select_from(Document), owner_id)
        return await self.session.scalar(query) or 0


class DocumentVersionRepository(Repository[DocumentVersion]):
    model = DocumentVersion

    async def latest_number(self, document_id: uuid.UUID) -> int:
        """The highest version number of a document (0 if it has none)."""
        query = select(func.max(DocumentVersion.version_number)).where(
            DocumentVersion.document_id == document_id
        )
        return await self.session.scalar(query) or 0

    async def bytes_used(self, owner_id: uuid.UUID) -> int:
        """The total size of every stored file (all versions) of the owner's documents."""
        query = (
            select(func.coalesce(func.sum(DocumentVersion.file_size_bytes), 0))
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(Document.owner_id == owner_id)
        )
        return int(await self.session.scalar(query) or 0)

    async def bytes_used_by_everyone(self) -> int:
        """The total size of every stored file (all versions) of every user."""
        query = select(func.coalesce(func.sum(DocumentVersion.file_size_bytes), 0))
        return int(await self.session.scalar(query) or 0)

    async def get_by_hash(
        self, document_id: uuid.UUID, content_hash: str
    ) -> DocumentVersion | None:
        query = select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.content_hash == content_hash,
        )
        return await self.session.scalar(query)

    async def storage_paths(self, document_id: uuid.UUID) -> list[str]:
        """Where every version's file is stored (needed to delete the files)."""
        query = select(DocumentVersion.storage_path).where(
            DocumentVersion.document_id == document_id
        )
        return list(await self.session.scalars(query))

    async def latest(self, document_id: uuid.UUID) -> DocumentVersion | None:
        """The newest version of a document."""
        query = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number.desc())
            .limit(1)
        )
        return await self.session.scalar(query)

    async def find_document_with_text(
        self, owner_id: uuid.UUID, text_hash: str, other_than: uuid.UUID
    ) -> uuid.UUID | None:
        """Another document of the same owner with a version whose text is exactly the same."""
        query = (
            select(Document.id)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .where(
                Document.owner_id == owner_id,
                Document.id != other_than,
                DocumentVersion.text_hash == text_hash,
            )
            .order_by(Document.created_at)
            .limit(1)
        )
        return await self.session.scalar(query)


class DocumentBlockRepository(Repository[DocumentBlock]):
    model = DocumentBlock

    async def replace(self, version_id: uuid.UUID, blocks: list[DocumentBlock]) -> None:
        """Remove a version's old blocks (from an earlier run) and add the new ones."""
        await self.session.execute(
            delete(DocumentBlock).where(DocumentBlock.document_version_id == version_id)
        )
        self.session.add_all(blocks)
        await self.flush()

    async def list_for_version(
        self, version_id: uuid.UUID, limit: int, offset: int
    ) -> list[DocumentBlock]:
        """One page of a version's blocks, in reading order."""
        query = (
            select(DocumentBlock)
            .where(DocumentBlock.document_version_id == version_id)
            .order_by(DocumentBlock.block_index)
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def count_for_version(self, version_id: uuid.UUID) -> int:
        query = select(func.count()).where(DocumentBlock.document_version_id == version_id)
        return await self.session.scalar(query) or 0

    async def all_for_version(self, version_id: uuid.UUID) -> list[DocumentBlock]:
        """Every block of a version, in reading order (to chunk them again)."""
        query = (
            select(DocumentBlock)
            .where(DocumentBlock.document_version_id == version_id)
            .order_by(DocumentBlock.block_index)
        )
        return list(await self.session.scalars(query))


class ChunkRepository(Repository[Chunk]):
    model = Chunk

    async def replace(self, version_id: uuid.UUID, chunks: list[Chunk]) -> None:
        """Remove a version's old chunks (and so their embeddings) and add the new ones."""
        await self.session.execute(delete(Chunk).where(Chunk.document_version_id == version_id))
        self.session.add_all(chunks)
        await self.flush()

    async def list_for_version(self, version_id: uuid.UUID, limit: int, offset: int) -> list[Chunk]:
        """One page of a version's chunks, in reading order."""
        query = (
            select(Chunk)
            .where(Chunk.document_version_id == version_id)
            .order_by(Chunk.chunk_index)
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def count_for_version(self, version_id: uuid.UUID) -> int:
        query = select(func.count()).where(Chunk.document_version_id == version_id)
        return await self.session.scalar(query) or 0


class ProcessingJobRepository(Repository[ProcessingJob]):
    model = ProcessingJob

    async def get_for_update(self, job_id: uuid.UUID) -> ProcessingJob | None:
        """The job, locked until commit, with fresh values."""
        query = (
            select(ProcessingJob)
            .where(ProcessingJob.id == job_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(query)

    async def latest_for_version(
        self, version_id: uuid.UUID, job_type: JobType
    ) -> ProcessingJob | None:
        query = (
            select(ProcessingJob)
            .where(
                ProcessingJob.document_version_id == version_id,
                ProcessingJob.job_type == job_type,
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(query)

    async def for_version(self, version_id: uuid.UUID) -> list[ProcessingJob]:
        """Every job of a version, oldest first."""
        query = (
            select(ProcessingJob)
            .where(ProcessingJob.document_version_id == version_id)
            .order_by(ProcessingJob.created_at, ProcessingJob.id)
            .execution_options(populate_existing=True)
        )
        return list(await self.session.scalars(query))

    async def page(
        self, status: JobStatus | None, dead_letters: bool, limit: int, offset: int
    ) -> list[tuple[ProcessingJob, DocumentVersion]]:
        """Jobs of every owner (administrators), newest first, with their versions."""
        query = self._filtered(
            select(ProcessingJob, DocumentVersion).join(
                DocumentVersion, DocumentVersion.id == ProcessingJob.document_version_id
            ),
            status,
            dead_letters,
        )
        query = query.order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
        return [tuple(row) for row in await self.session.execute(query.limit(limit).offset(offset))]

    async def count(self, status: JobStatus | None, dead_letters: bool) -> int:
        query = self._filtered(select(func.count(ProcessingJob.id)), status, dead_letters)
        return await self.session.scalar(query) or 0

    @staticmethod
    def _filtered(query: Select, status: JobStatus | None, dead_letters: bool) -> Select:
        if status is not None:
            query = query.where(ProcessingJob.status == status)
        if dead_letters:
            query = query.where(ProcessingJob.dead_lettered_at.is_not(None))
        return query

    async def unfinished(self, job_type: JobType) -> list[ProcessingJob]:
        """Jobs still waiting or running, locked until commit."""
        query = (
            select(ProcessingJob)
            .where(
                ProcessingJob.job_type == job_type,
                ProcessingJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
            )
            .with_for_update()
        )
        return list(await self.session.scalars(query))
