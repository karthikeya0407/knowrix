"""Database access for golden datasets, evaluation runs and their results. Only
administrators reach these (checked by the endpoints), so nothing here is limited by owner."""

import uuid

from sqlalchemy import func, select, text

from app.models import (
    Chunk,
    Document,
    DocumentBlock,
    DocumentStatus,
    DocumentVersion,
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
    EvaluationRunStatus,
)
from app.repositories.base import Repository
from app.repositories.search_scope import newest_version_of_document

UNFINISHED = (EvaluationRunStatus.QUEUED, EvaluationRunStatus.RUNNING)
# Any fixed number: names the lock that lets one request at a time start a run.
START_LOCK = 14_085


class EvaluationDatasetRepository(Repository[EvaluationDataset]):
    model = EvaluationDataset

    async def find_same(self, name: str, content_hash: str) -> EvaluationDataset | None:
        return await self.session.scalar(
            select(EvaluationDataset).where(
                EvaluationDataset.name == name, EvaluationDataset.content_hash == content_hash
            )
        )

    async def latest_version(self, name: str) -> int:
        query = select(func.max(EvaluationDataset.version)).where(EvaluationDataset.name == name)
        return await self.session.scalar(query) or 0

    async def page(self, limit: int, offset: int) -> list[EvaluationDataset]:
        query = (
            select(EvaluationDataset)
            .order_by(EvaluationDataset.name, EvaluationDataset.version.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def count(self) -> int:
        return await self.session.scalar(select(func.count(EvaluationDataset.id))) or 0


class EvaluationRunRepository(Repository[EvaluationRun]):
    model = EvaluationRun

    async def lock_starting(self) -> None:
        """Wait until no other request is starting a run (released at commit or rollback)."""
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(:key)").bindparams(key=START_LOCK)
        )

    async def unfinished(self) -> list[EvaluationRun]:
        return list(
            await self.session.scalars(
                select(EvaluationRun).where(EvaluationRun.status.in_(UNFINISHED))
            )
        )

    async def page(
        self, dataset_id: uuid.UUID | None, limit: int, offset: int
    ) -> list[EvaluationRun]:
        """Newest first."""
        query = select(EvaluationRun).order_by(
            EvaluationRun.created_at.desc(), EvaluationRun.id.desc()
        )
        if dataset_id is not None:
            query = query.where(EvaluationRun.dataset_id == dataset_id)
        return list(await self.session.scalars(query.limit(limit).offset(offset)))

    async def count(self, dataset_id: uuid.UUID | None) -> int:
        query = select(func.count(EvaluationRun.id))
        if dataset_id is not None:
            query = query.where(EvaluationRun.dataset_id == dataset_id)
        return await self.session.scalar(query) or 0


class EvaluationResultRepository(Repository[EvaluationResult]):
    model = EvaluationResult

    async def page(self, run_id: uuid.UUID, limit: int, offset: int) -> list[EvaluationResult]:
        query = (
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.position)
            .limit(limit)
            .offset(offset)
        )
        return list(await self.session.scalars(query))

    async def all_for(self, run_id: uuid.UUID) -> list[EvaluationResult]:
        query = (
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.position)
        )
        return list(await self.session.scalars(query))

    async def counts(self, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        query = (
            select(EvaluationResult.run_id, func.count())
            .where(EvaluationResult.run_id.in_(run_ids))
            .group_by(EvaluationResult.run_id)
        )
        return {run_id: count for run_id, count in await self.session.execute(query)}


class CorpusRepository(Repository[Document]):
    """The documents an evaluation run searches: the owner's ready documents, newest version."""

    model = Document

    async def documents(self, owner_id: uuid.UUID) -> list[tuple[Document, DocumentVersion, int]]:
        """Each document with its newest version and that version's number of chunks."""
        chunks = (
            select(func.count(Chunk.id))
            .where(Chunk.document_version_id == DocumentVersion.id)
            .correlate(DocumentVersion)
            .scalar_subquery()
        )
        query = (
            select(Document, DocumentVersion, chunks)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .where(
                Document.owner_id == owner_id,
                Document.status == DocumentStatus.READY,
                newest_version_of_document(),
            )
            .order_by(Document.original_filename, Document.id)
        )
        return [tuple(row) for row in await self.session.execute(query)]

    async def blocks(self, version_id: uuid.UUID) -> list[DocumentBlock]:
        query = (
            select(DocumentBlock)
            .where(DocumentBlock.document_version_id == version_id)
            .order_by(DocumentBlock.block_index)
        )
        return list(await self.session.scalars(query))
