"""Retrieval results (TD-087): the chunks a search found, for the same question, settings and
documents. Reranking makes a search cost about half a second; a repeated question costs a
cache lookup instead.

**Invalidation:** the key holds a fingerprint of the documents the search may see: how many
there are and when the last one changed (`documents.updated_at`, which every status change
and new version updates; a deletion changes the count). Uploading, processing, re-processing
or deleting a document changes the fingerprint, so older entries are never read again and
expire on their own (`KNOWRIX_CACHE_RETRIEVAL_TTL_SECONDS`). The fingerprint is read from
PostgreSQL on every search (one indexed query), so no invalidation message can be lost.

Keys are per scope (one user's documents, or every document for administrators), so one
user's results can never be served to another. Values are JSON.
"""

import hashlib
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, replace
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.store import Cache, store_later
from app.models import Document
from app.retrieval.base import RetrievalResult, RetrievedChunk

KIND = "retrieval"


async def corpus_fingerprint(session: AsyncSession, owner_id: uuid.UUID | None) -> str:
    query = select(func.count(Document.id), func.max(Document.updated_at))
    if owner_id is not None:
        query = query.where(Document.owner_id == owner_id)
    count, latest = (await session.execute(query)).one()
    return f"{count}:{latest.isoformat() if latest else '-'}"


def _encode(result: RetrievalResult) -> bytes:
    data = asdict(result)
    return json.dumps(data, default=str, separators=(",", ":")).encode()


def _decode(raw: bytes) -> RetrievalResult:
    data = json.loads(raw)
    results = []
    for item in data["results"]:
        for name in ("chunk_id", "document_id"):
            item[name] = uuid.UUID(item[name])
        results.append(RetrievedChunk(**item))
    data["results"] = results
    return RetrievalResult(**data)


class RetrievalCache:
    def __init__(self, cache: Cache, ttl_seconds: float) -> None:
        self.cache = cache
        self.ttl_seconds = ttl_seconds

    async def get_or_compute(
        self,
        session: AsyncSession,
        kind: str,
        owner_id: uuid.UUID | None,
        params: dict[str, Any],
        compute: Callable[[], Awaitable[RetrievalResult]],
    ) -> tuple[RetrievalResult, bool]:
        """The cached result, or a freshly computed one (then stored). True on a hit."""
        started = time.perf_counter()
        fingerprint = await corpus_fingerprint(session, owner_id)
        digest = hashlib.sha256(
            json.dumps(params, sort_keys=True, default=str).encode()
        ).hexdigest()
        scope = str(owner_id) if owner_id is not None else "all"
        key = f"ret:{kind}:{scope}:{fingerprint}:{digest}"
        raw = await self.cache.get(key)
        if raw is not None:
            try:
                result = _decode(raw)
            except (KeyError, TypeError, ValueError):
                result = None
            if result is not None:
                self.cache.stats.record(KIND, True)
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                return replace(result, timings_ms={"cache": elapsed, "total": elapsed}), True
        self.cache.stats.record(KIND, False)
        result = await compute()
        store_later(self.cache.set(key, _encode(result), self.ttl_seconds))
        return result, False
