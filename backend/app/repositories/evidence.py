"""Database look-ups behind evidence checks (TD-084): which question words no document
mentions, when each source was uploaded, and whether a cited source is still current."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import bindparam, cast, literal, select, text
from sqlalchemy.dialects.postgresql import TSQUERY

from app.models import Chunk, DocumentVersion
from app.repositories.search_scope import filtered, newest_version_of_document, searchable
from app.retrieval.base import SearchFilters
from app.retrieval.text_search import tsquery_term

_LEXEMES = text("SELECT ARRAY(SELECT lexeme FROM unnest(knowrix_search_vector(:term)))")


class EvidenceRepository:
    def __init__(self, session) -> None:
        self.session = session

    async def unknown_terms(
        self,
        terms: Sequence[str],
        owner_id: uuid.UUID | None,
        filters: SearchFilters | None = None,
    ) -> list[str]:
        """The terms that occur in none of the chunks the owner may search (same scope and
        word normalisation as keyword search, TD-079; a word also counts as present when a
        longer word starts with it). Words the normaliser drops count as present."""
        filters = filters or SearchFilters()
        unknown = []
        for term in terms:
            lexemes = (await self.session.execute(_LEXEMES, {"term": term})).scalar_one()
            if not lexemes:
                continue
            query_text = " | ".join(f"{tsquery_term(lexeme)}:*" for lexeme in lexemes)
            query = searchable(select(literal(1)).select_from(Chunk), owner_id).where(
                Chunk.search_vector.op("@@")(cast(bindparam("words", query_text), TSQUERY))
            )
            query = filtered(query, filters.document_ids, filters.content_types).limit(1)
            if (await self.session.execute(query)).first() is None:
                unknown.append(term)
        return unknown

    async def upload_dates(self, document_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, datetime]:
        """When the newest version of each document was uploaded."""
        if not document_ids:
            return {}
        query = select(DocumentVersion.document_id, DocumentVersion.created_at).where(
            DocumentVersion.document_id.in_(list(set(document_ids))),
            newest_version_of_document(),
        )
        return {row.document_id: row.created_at for row in await self.session.execute(query)}

    async def superseded_chunks(self, chunk_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
        """The chunks that belong to a version that is no longer its document's newest."""
        if not chunk_ids:
            return set()
        query = (
            select(Chunk.id)
            .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
            .where(Chunk.id.in_(list(set(chunk_ids))), ~newest_version_of_document())
        )
        return set(await self.session.scalars(query))
