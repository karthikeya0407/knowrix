"""Database access for embeddings: storing them, counting them per model, and finding the
chunks nearest to a vector (limited to what the caller may see)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Select, and_, bindparam, delete, func, insert, select, text
from sqlalchemy.orm import aliased

from app.embeddings.base import EmbeddingSpec
from app.embeddings.indexing import vector_expression
from app.models import Chunk, Document, DocumentStatus, DocumentVersion, Embedding
from app.repositories.base import Repository


@dataclass
class StoredModel:
    """How many of a version's chunks have vectors from one model version."""

    name: str
    version: str
    dimensions: int
    count: int


@dataclass
class NearChunk:
    chunk: Chunk
    document_id: uuid.UUID
    # Cosine distance: 0 = same direction, 1 = unrelated, 2 = opposite.
    distance: float
    document_title: str = ""
    filename: str = ""
    content_type: str = ""
    version_number: int = 0


def _same_model(spec: EmbeddingSpec):
    """The model condition, written as literal values. A partial index can only be used when
    the planner sees the value itself, not a placeholder filled in later."""
    return and_(
        Embedding.model_name == bindparam("model_name", spec.name, literal_execute=True),
        Embedding.model_version == bindparam("model_version", spec.version, literal_execute=True),
    )


def _newest_version_of_document():
    newer = aliased(DocumentVersion)
    newest = (
        select(func.max(newer.version_number))
        .where(newer.document_id == DocumentVersion.document_id)
        .scalar_subquery()
    )
    return DocumentVersion.version_number == newest


class EmbeddingRepository(Repository[Embedding]):
    model = Embedding

    async def add_for_chunks(
        self, spec: EmbeddingSpec, chunk_ids: Sequence[uuid.UUID], vectors: Sequence[list[float]]
    ) -> None:
        """Store one vector per chunk for this model, replacing any it had already."""
        if len(chunk_ids) != len(vectors):
            raise ValueError("one vector per chunk is needed")
        if not chunk_ids:
            return
        await self.session.execute(
            delete(Embedding).where(
                Embedding.chunk_id.in_(chunk_ids),
                Embedding.model_name == spec.name,
                Embedding.model_version == spec.version,
            )
        )
        rows = [
            {
                "chunk_id": chunk_id,
                "model_name": spec.name,
                "model_version": spec.version,
                "dimensions": spec.dimensions,
                "embedding": vector,
            }
            for chunk_id, vector in zip(chunk_ids, vectors, strict=True)
        ]
        await self.session.execute(insert(Embedding), rows)

    async def models_for_version(self, version_id: uuid.UUID) -> list[StoredModel]:
        """Each model version that has vectors for this document version, and how many."""
        query = (
            select(
                Embedding.model_name,
                Embedding.model_version,
                Embedding.dimensions,
                func.count(),
            )
            .join(Chunk, Chunk.id == Embedding.chunk_id)
            .where(Chunk.document_version_id == version_id)
            .group_by(Embedding.model_name, Embedding.model_version, Embedding.dimensions)
            .order_by(Embedding.model_name, Embedding.model_version)
        )
        return [StoredModel(*row) for row in (await self.session.execute(query)).all()]

    async def chunks_without(self, version_id: uuid.UUID, spec: EmbeddingSpec) -> list[Chunk]:
        """The version's chunks that have no vector from this model version, in order."""
        has_vector = (
            select(Embedding.id).where(Embedding.chunk_id == Chunk.id, _same_model(spec)).exists()
        )
        query = (
            select(Chunk)
            .where(Chunk.document_version_id == version_id, ~has_vector)
            .order_by(Chunk.chunk_index)
        )
        return list(await self.session.scalars(query))

    async def versions_missing(self, spec: EmbeddingSpec) -> list[uuid.UUID]:
        """Newest versions of ready documents with at least one chunk lacking this model's
        vector (oldest documents first). Used to embed older documents after a model change."""
        has_vector = (
            select(Embedding.id).where(Embedding.chunk_id == Chunk.id, _same_model(spec)).exists()
        )
        query = (
            select(DocumentVersion.id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(
                Document.status == DocumentStatus.READY,
                _newest_version_of_document(),
                select(Chunk.id)
                .where(Chunk.document_version_id == DocumentVersion.id, ~has_vector)
                .exists(),
            )
            .order_by(Document.created_at, DocumentVersion.id)
        )
        return list(await self.session.scalars(query))

    async def delete_other_models(self, spec: EmbeddingSpec) -> int:
        """Remove every vector not made by this model version. Returns how many were removed."""
        result = await self.session.execute(
            delete(Embedding).where(
                (Embedding.model_name != spec.name) | (Embedding.model_version != spec.version)
            )
        )
        return result.rowcount or 0

    async def nearest(
        self,
        spec: EmbeddingSpec,
        query_vector: list[float],
        limit: int,
        owner_id: uuid.UUID | None,
        *,
        document_ids: Sequence[uuid.UUID] | None = None,
        content_types: Sequence[str] | None = None,
        ef_search: int | None = None,
    ) -> list[NearChunk]:
        """The chunks closest to `query_vector`, nearest first.

        Only the newest version of ready documents counts, only the owner's documents
        (`owner_id=None` = every owner, for administrators), and only the given documents and
        file types if those are set. The HNSW index of the model is used; with filters it keeps
        scanning until enough rows pass them (pgvector's iterative scan).
        """
        await self.prepare_vector_search(ef_search)
        query = nearest_query(
            spec,
            query_vector,
            limit,
            owner_id,
            document_ids=document_ids,
            content_types=content_types,
        )
        rows = (await self.session.execute(query)).all()
        return [
            NearChunk(
                chunk=row.Chunk,
                document_id=row.document_id,
                distance=float(row.distance),
                document_title=row.title,
                filename=row.original_filename,
                content_type=row.content_type,
                version_number=row.version_number,
            )
            for row in rows
        ]

    async def prepare_vector_search(self, ef_search: int | None = None) -> None:
        """Search settings for the current transaction only."""
        if ef_search is not None:
            # SET cannot take a placeholder; the value is a checked integer.
            await self.session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))
        await self.session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))


def nearest_query(
    spec: EmbeddingSpec,
    query_vector: list[float],
    limit: int,
    owner_id: uuid.UUID | None,
    *,
    document_ids: Sequence[uuid.UUID] | None = None,
    content_types: Sequence[str] | None = None,
) -> Select:
    """Rows of (chunk, document id, title, file name, content type, version number, cosine
    distance), nearest first. See `nearest`."""
    distance = vector_expression(spec.dimensions).cosine_distance(query_vector)
    query: Select = (
        select(
            Chunk,
            Document.id.label("document_id"),
            Document.title,
            Document.original_filename,
            Document.content_type,
            DocumentVersion.version_number,
            distance.label("distance"),
        )
        .join(Embedding, Embedding.chunk_id == Chunk.id)
        .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(
            _same_model(spec),
            Document.status == DocumentStatus.READY,
            _newest_version_of_document(),
        )
    )
    if owner_id is not None:
        query = query.where(Document.owner_id == owner_id)
    if document_ids is not None:
        query = query.where(Document.id.in_(list(document_ids)))
    if content_types is not None:
        query = query.where(Document.content_type.in_(list(content_types)))
    return query.order_by(distance).limit(limit)
