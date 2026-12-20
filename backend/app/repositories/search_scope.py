"""Which chunks a search may return. Shared by every retriever, so dense and keyword search
can never disagree on what a user may see: only the newest version of ready documents, only
the owner's documents (unless `owner_id` is None, for administrators, TD-045), and only the
requested documents and file types."""

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import aliased

from app.models import Chunk, Document, DocumentStatus, DocumentVersion


def newest_version_of_document():
    newer = aliased(DocumentVersion)
    newest = (
        select(func.max(newer.version_number))
        .where(newer.document_id == DocumentVersion.document_id)
        .scalar_subquery()
    )
    return DocumentVersion.version_number == newest


def searchable(query: Select, owner_id: uuid.UUID | None) -> Select:
    """Join `query` (which selects from `Chunk`) to the chunk's version and document, and
    keep only what the owner may search."""
    query = (
        query.join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(Document.status == DocumentStatus.READY, newest_version_of_document())
    )
    if owner_id is not None:
        query = query.where(Document.owner_id == owner_id)
    return query


def filtered(
    query: Select,
    document_ids: Sequence[uuid.UUID] | None,
    content_types: Sequence[str] | None,
) -> Select:
    """Keep only the requested documents and file types (`None` = no limit). `query` must
    already be joined to `Document`."""
    if document_ids is not None:
        query = query.where(Document.id.in_(list(document_ids)))
    if content_types is not None:
        query = query.where(Document.content_type.in_(list(content_types)))
    return query
