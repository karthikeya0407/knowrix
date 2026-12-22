"""Hybrid retrieval: dense and sparse search at the same time, fused into one list (TD-081).

Each retriever runs in its own database session (one session cannot run two queries at
once), so the question's embedding (a worker thread) and the keyword search overlap. Both
apply the same visibility rule and filters (`search_scope`), so fusion only ever sees chunks
the caller may read. Each retriever contributes its best `candidates` chunks; `fusion.fuse`
merges duplicates and orders them (RRF by default), and the top K are returned with each
retriever's own rank and score (`sources`).

Dense and sparse each win different questions (EXPERIMENT_LOG EXP-A-2); fused, they find
more of the evidence than either alone (EXP-B-1).
"""

import asyncio
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.telemetry import step
from app.embeddings.base import EmbeddingModel
from app.retrieval.base import RetrievalResult, RetrievedChunk, SearchFilters
from app.retrieval.dense import DenseRetriever
from app.retrieval.fusion import DEFAULT_RRF_K, FusionMethod, Ranked, fuse
from app.retrieval.sparse import SparseRetriever


@dataclass(frozen=True)
class FusionSettings:
    method: FusionMethod = "rrf"
    k: int = DEFAULT_RRF_K
    # Chunks each retriever contributes (at least `top_k` are always asked for).
    candidates: int = 20
    weights: dict[str, float] = field(default_factory=lambda: {"dense": 1.0, "sparse": 1.0})

    def describe(self) -> dict:
        described = {"method": self.method, "candidates": self.candidates}
        if self.method == "rrf":
            described["k"] = self.k
        described["weights"] = dict(self.weights)
        return described


class HybridRetriever:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        embedder: EmbeddingModel,
        *,
        ef_search: int | None = None,
        k1: float = 1.2,
        b: float = 0.75,
    ) -> None:
        self.session_factory = session_factory
        self.embedder = embedder
        self.ef_search = ef_search
        self.k1 = k1
        self.b = b

    async def retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
        fusion: FusionSettings | None = None,
    ) -> RetrievalResult:
        with step("hybrid", "retrieval.hybrid", **{"knowrix.top_k": top_k}):
            return await self._retrieve(query, owner_id, top_k, filters, fusion)

    async def _retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
        fusion: FusionSettings | None = None,
    ) -> RetrievalResult:
        """The `top_k` best chunks after fusing dense and sparse results, best first.

        A retriever whose weight is 0 is not run (it could not change the order). Raises what
        a retriever raises (an `EmbeddingError` when the model cannot be loaded); the other
        retriever is then left to finish and its result discarded.
        """
        fusion = fusion or FusionSettings()
        per_retriever = max(fusion.candidates, top_k)
        runners = {"dense": self._dense, "sparse": self._sparse}
        active = [name for name in runners if fusion.weights.get(name, 0) > 0]
        started = time.perf_counter()
        outcomes = await asyncio.gather(
            *(runners[name](query, owner_id, per_retriever, filters) for name in active),
            return_exceptions=True,
        )
        for outcome in outcomes:
            if isinstance(outcome, BaseException):
                raise outcome
        found = dict(zip(active, cast(list[RetrievalResult], outcomes), strict=True))
        retrieved = time.perf_counter()

        by_id: dict[uuid.UUID, RetrievedChunk] = {}
        lists: dict[str, list[Ranked]] = {}
        for name, result in found.items():
            lists[name] = [Ranked(item.chunk_id, item.score) for item in result.results]
            for item in result.results:
                by_id.setdefault(item.chunk_id, item)
        weights = {name: fusion.weights[name] for name in active}
        with step("fusion", "retrieval.fusion", **{"knowrix.fusion.method": fusion.method}):
            fused = fuse(lists, method=fusion.method, k=fusion.k, weights=weights)[:top_k]
        results = [
            replace(
                by_id[item.key],  # type: ignore[index]
                rank=rank,
                score=round(item.score, 8),
                sources={
                    name: {"rank": c.rank, "score": c.score} for name, c in item.sources.items()
                },
            )
            for rank, item in enumerate(fused, start=1)
        ]
        finished = time.perf_counter()
        timings = {name: result.timings_ms["total"] for name, result in found.items()}
        return RetrievalResult(
            results=results,
            model=found["dense"].model if "dense" in found else None,
            ranking=found["sparse"].ranking if "sparse" in found else None,
            fusion=fusion.describe(),
            timings_ms={
                **timings,
                # The retrievers ran at the same time: "retrieval" is the slower of them plus
                # scheduling, not their sum.
                "retrieval": round((retrieved - started) * 1000, 2),
                "fusion": round((finished - retrieved) * 1000, 2),
                "total": round((finished - started) * 1000, 2),
            },
        )

    async def _dense(
        self, query: str, owner_id: uuid.UUID | None, top_k: int, filters: SearchFilters | None
    ) -> RetrievalResult:
        async with self.session_factory() as session:
            retriever = DenseRetriever(session, self.embedder, ef_search=self.ef_search)
            return await retriever.retrieve(query, owner_id, top_k, filters)

    async def _sparse(
        self, query: str, owner_id: uuid.UUID | None, top_k: int, filters: SearchFilters | None
    ) -> RetrievalResult:
        async with self.session_factory() as session:
            retriever = SparseRetriever(session, k1=self.k1, b=self.b)
            return await retriever.retrieve(query, owner_id, top_k, filters)
