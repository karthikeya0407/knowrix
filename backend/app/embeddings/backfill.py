"""Embedding older documents with the current model, e.g. after the model was changed.

Run from backend/ (Docker running):

    uv run python -m app.embeddings.backfill            # embed what is missing
    uv run python -m app.embeddings.backfill --prune    # ...then delete other models' vectors

Only the newest version of ready documents is embedded; their chunks stay as they are. One
document is done per transaction, so stopping halfway loses nothing. Documents processed before
chunking existed have no chunks: process those again instead (POST /documents/{id}/process).
"""

import argparse
import asyncio
import logging
import sys
import uuid
from dataclasses import dataclass

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.embeddings.base import EmbeddingModel, EmbeddingSpec
from app.embeddings.validation import validate_vectors
from app.repositories.audit import AuditEventRepository
from app.repositories.documents import DocumentRepository, DocumentVersionRepository
from app.repositories.embeddings import EmbeddingRepository

logger = logging.getLogger(__name__)


@dataclass
class BackfillResult:
    model: EmbeddingSpec
    versions: int = 0
    chunks: int = 0
    # Versions skipped because they changed while being embedded (processed again meanwhile).
    skipped: int = 0
    pruned: int = 0


async def backfill(
    session_factory: async_sessionmaker[AsyncSession],
    embedder: EmbeddingModel,
    *,
    prune: bool = False,
) -> BackfillResult:
    spec = await run_in_threadpool(embedder.spec)
    result = BackfillResult(spec)
    async with session_factory() as session:
        version_ids = await EmbeddingRepository(session).versions_missing(spec)

    for version_id in version_ids:
        try:
            embedded = await _embed_version(session_factory, embedder, spec, version_id)
        except IntegrityError:
            # Its chunks were replaced while this ran; the new run embeds them itself.
            result.skipped += 1
            continue
        if embedded:
            result.versions += 1
            result.chunks += embedded

    if prune:
        async with session_factory() as session:
            result.pruned = await EmbeddingRepository(session).delete_other_models(spec)
            await session.commit()
    return result


async def _embed_version(
    session_factory: async_sessionmaker[AsyncSession],
    embedder: EmbeddingModel,
    spec: EmbeddingSpec,
    version_id: uuid.UUID,
) -> int:
    async with session_factory() as session:
        version = await DocumentVersionRepository(session).get(version_id)
        if version is None:
            return 0
        # Lock the document first, as processing does, so the two never wait for each other.
        document = await DocumentRepository(session).get_visible(
            version.document_id, None, for_update=True
        )
        if document is None:
            return 0
        embeddings = EmbeddingRepository(session)
        chunks = await embeddings.chunks_without(version_id, spec)
        if not chunks:
            return 0
        texts = [chunk.content for chunk in chunks]
        vectors = validate_vectors(
            await run_in_threadpool(embedder.embed_documents, texts), len(texts), spec.dimensions
        )
        lengths = await run_in_threadpool(embedder.count_tokens, texts)
        await embeddings.add_for_chunks(spec, [chunk.id for chunk in chunks], vectors)
        version.extracted_metadata = version.extracted_metadata | {
            "embedding": spec.describe()
            | {
                "chunks": len(chunks),
                "truncated": sum(1 for n in lengths if n > embedder.max_tokens),
                "backfilled": True,
            }
        }
        await AuditEventRepository(session).record(
            "document.embedded",
            target_type="document",
            target_id=document.id,
            details={"version": version.version_number, "chunks": len(chunks)} | spec.describe(),
        )
        await session.commit()
        return len(chunks)


async def _main(prune: bool) -> BackfillResult:
    from app.core.config import get_settings
    from app.db.postgres import PostgresDatabase
    from app.embeddings.factory import create_embedding_model

    settings = get_settings()
    database = PostgresDatabase(settings)
    try:
        return await backfill(
            database.session_factory, create_embedding_model(settings), prune=prune
        )
    finally:
        await database.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--prune", action="store_true", help="afterwards delete vectors of every other model"
    )
    args = parser.parse_args()
    if sys.platform == "win32":
        # Async psycopg does not work with Windows' default event loop (Proactor).
        result = asyncio.run(_main(args.prune), loop_factory=asyncio.SelectorEventLoop)
    else:
        result = asyncio.run(_main(args.prune))
    print(
        f"model {result.model.name} ({result.model.version}, {result.model.dimensions} dims): "
        f"{result.chunks} chunks embedded in {result.versions} documents, "
        f"{result.skipped} skipped, {result.pruned} other vectors deleted"
    )


if __name__ == "__main__":
    main()
