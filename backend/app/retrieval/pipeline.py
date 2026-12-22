"""The retrieval step answers use (TD-082): hybrid candidates, reranked by a cross-encoder.

1. Candidate generation: hybrid search (TD-081) returns its best `candidates` fused chunks.
2. Candidate scoring: the reranker reads the question with each candidate's text, in a worker
   thread (the model is CPU work).
3. Ranking and top-N selection: candidates sorted by reranker score (ties keep the fused
   order), the first `top_k` returned. Each result keeps where dense and sparse search placed
   it and adds its place in the fused list (`sources["hybrid"]`).

Reranking can be switched off per request or by setting; the hybrid order is then returned.
Hybrid search put the answer first less often than the better single retriever (KNOWN_ISSUES
KI-051); reranking is measured to fix that in EXPERIMENT_LOG EXP-C-1.
"""

import time
import uuid
from dataclasses import dataclass, replace

from starlette.concurrency import run_in_threadpool

from app.core.telemetry import step
from app.retrieval.base import RetrievalResult, SearchFilters
from app.retrieval.hybrid import FusionSettings, HybridRetriever
from app.retrieval.rerank import Reranker


@dataclass(frozen=True)
class RerankSettings:
    enabled: bool = True
    # Fused candidates read by the reranker (at least top_k are always fetched).
    candidates: int = 20


class RerankedRetriever:
    def __init__(self, hybrid: HybridRetriever, reranker: Reranker) -> None:
        self.hybrid = hybrid
        self.reranker = reranker

    async def retrieve(
        self,
        query: str,
        owner_id: uuid.UUID | None,
        top_k: int,
        filters: SearchFilters | None = None,
        fusion: FusionSettings | None = None,
        rerank: RerankSettings | None = None,
    ) -> RetrievalResult:
        """The `top_k` best chunks: hybrid candidates reordered by the reranker. Raises
        `RerankError` (an `EmbeddingError`) if the reranking model cannot be used."""
        rerank = rerank or RerankSettings()
        if not rerank.enabled:
            return await self.hybrid.retrieve(query, owner_id, top_k, filters, fusion)

        started = time.perf_counter()
        candidates = await self.hybrid.retrieve(
            query, owner_id, max(rerank.candidates, top_k), filters, fusion
        )
        reranking_started = time.perf_counter()
        texts = [item.content for item in candidates.results]
        with step(
            "rerank",
            "retrieval.rerank",
            **{"knowrix.rerank.model": self.reranker.name, "knowrix.rerank.candidates": len(texts)},
        ):
            scores = await run_in_threadpool(self.reranker.score, query, texts)
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:top_k]
        results = []
        for rank, index in enumerate(order, start=1):
            item = candidates.results[index]
            sources = dict(item.sources or {})
            sources["hybrid"] = {"rank": item.rank, "score": item.score}
            results.append(replace(item, rank=rank, score=round(scores[index], 6), sources=sources))
        finished = time.perf_counter()
        return RetrievalResult(
            results=results,
            model=candidates.model,
            ranking=candidates.ranking,
            fusion=candidates.fusion,
            reranking={"model": self.reranker.name, "candidates": len(texts)},
            timings_ms={
                **{f"hybrid_{step}": ms for step, ms in candidates.timings_ms.items()},
                "rerank": round((finished - reranking_started) * 1000, 2),
                "total": round((finished - started) * 1000, 2),
            },
        )
