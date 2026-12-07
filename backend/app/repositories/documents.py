"""Database access for documents and their versions.

Every query that finds documents takes `owner_id`: only that user's documents are visible.
`owner_id=None` means "every owner" and is only passed for administrators.
"""

import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.orm import selectinload

from app.models import Document, DocumentVersion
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
