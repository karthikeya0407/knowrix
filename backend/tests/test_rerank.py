"""Reranking: the pipeline's ordering rules with a fake hybrid retriever, the stand-in
reranker, model registration and loading errors, and the retrieve request's validation."""

import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.retrieval.base import RetrievalResult, RetrievedChunk
from app.retrieval.pipeline import RerankedRetriever, RerankSettings
from app.retrieval.rerank import (
    QUANTIZED_MODELS,
    CrossEncoderReranker,
    RerankError,
    WordOverlapReranker,
    create_reranker,
    register_quantized_models,
)
from app.schemas.search import RetrieveRequest

BACKEND = Path(__file__).resolve().parents[1]


def _chunk(rank: int, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        rank=rank,
        score=round(1 / (60 + rank), 8),
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="doc",
        filename="doc.md",
        content_type="text/markdown",
        version_number=1,
        chunk_index=rank,
        content=content,
        token_count=5,
        page_number=None,
        start_char=0,
        end_char=len(content),
        sources={"dense": {"rank": rank, "score": 0.5}},
    )


class FakeHybrid:
    """Returns fixed fused candidates and remembers how it was called."""

    def __init__(self, contents: list[str]) -> None:
        self.contents = contents
        self.calls: list[int] = []

    async def retrieve(self, query, owner_id, top_k, filters=None, fusion=None):
        self.calls.append(top_k)
        results = [_chunk(i, text) for i, text in enumerate(self.contents[:top_k], start=1)]
        return RetrievalResult(
            results=results,
            model={"model": "m"},
            ranking={"method": "bm25"},
            fusion={"method": "rrf"},
            timings_ms={"retrieval": 1.0, "fusion": 0.1, "total": 1.1},
        )


class FixedScores:
    name = "fixed"

    def __init__(self, scores: list[float]) -> None:
        self.scores = scores

    def score(self, query: str, texts):
        return self.scores[: len(texts)]


@pytest.mark.anyio
async def test_candidates_are_reordered_by_the_reranker_and_cut_to_top_k() -> None:
    hybrid = FakeHybrid(["a", "b", "c", "d"])
    retriever = RerankedRetriever(hybrid, FixedScores([0.1, 0.9, -2.0, 0.9]))  # type: ignore[arg-type]

    result = await retriever.retrieve("q", None, 2, rerank=RerankSettings(candidates=4))

    # b and d tie at 0.9: the earlier fused place (b, 2nd) wins.
    assert [r.content for r in result.results] == ["b", "d"]
    assert [r.rank for r in result.results] == [1, 2]
    assert [r.score for r in result.results] == [0.9, 0.9]
    assert result.results[0].sources == {
        "dense": {"rank": 2, "score": 0.5},
        "hybrid": {"rank": 2, "score": round(1 / 62, 8)},
    }
    assert result.reranking == {"model": "fixed", "candidates": 4}
    assert hybrid.calls == [4]
    assert set(result.timings_ms) == {
        "hybrid_retrieval",
        "hybrid_fusion",
        "hybrid_total",
        "rerank",
        "total",
    }


@pytest.mark.anyio
async def test_at_least_top_k_candidates_are_fetched_and_reranking_can_be_off() -> None:
    hybrid = FakeHybrid(["a", "b", "c"])
    retriever = RerankedRetriever(hybrid, FixedScores([0.0, 0.0, 1.0]))  # type: ignore[arg-type]

    await retriever.retrieve("q", None, 3, rerank=RerankSettings(candidates=1))
    off = await retriever.retrieve("q", None, 2, rerank=RerankSettings(enabled=False))

    assert hybrid.calls == [3, 2]
    assert [r.content for r in off.results] == ["a", "b"]
    assert off.reranking is None


def test_the_stand_in_scores_the_share_of_question_words_present() -> None:
    reranker = WordOverlapReranker()
    assert reranker.score("Paid holiday?", ["holiday is paid", "travel costs", ""]) == [
        1.0,
        0.0,
        0.0,
    ]
    assert reranker.score("  ", ["text"]) == [0.0]


def test_quantized_models_are_registered_once() -> None:
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    register_quantized_models()
    register_quantized_models()
    names = [model["model"] for model in TextCrossEncoder.list_supported_models()]

    for name in QUANTIZED_MODELS:
        assert names.count(name) == 1


def test_a_model_that_cannot_be_loaded_raises_rerank_error(tmp_path: Path) -> None:
    reranker = CrossEncoderReranker("no-such/reranker", cache_dir=tmp_path)

    assert reranker.score("q", []) == []  # nothing to score: the model is not even loaded
    with pytest.raises(RerankError, match="could not load the reranking model"):
        reranker.score("q", ["text"])


def test_settings_choose_the_reranker(settings: Settings) -> None:
    assert isinstance(create_reranker(settings), WordOverlapReranker)
    real = create_reranker(settings.model_copy(update={"rerank_provider": "fastembed"}))
    assert isinstance(real, CrossEncoderReranker)
    assert real.name == "knowrix/ms-marco-MiniLM-L-6-v2-int8"


def test_retrieve_requests_are_checked() -> None:
    request = RetrieveRequest(query=" holidays ", rerank={"enabled": False})
    assert request.query == "holidays" and request.rerank and request.rerank.enabled is False
    for bad in [
        {"query": "  "},
        {"query": "x", "rerank": {"candidates": 0}},
        {"query": "x", "rerank": {"candidates": 51}},
        {"query": "x", "rerank": {"model": "other"}},
        {"query": "x", "fusion": {"dense_weight": 0, "sparse_weight": 0}},
        {"query": "x", "retriever": "dense"},
    ]:
        with pytest.raises(ValidationError):
            RetrieveRequest(**bad)


def _downloaded(repository: str) -> bool:
    folder = BACKEND / ".models" / f"models--{repository.replace('/', '--')}" / "snapshots"
    return any(folder.glob("*/onnx/model_quantized.onnx"))


@pytest.mark.skipif(
    not _downloaded("Xenova/ms-marco-MiniLM-L-6-v2"),
    reason="the reranking model is not downloaded (no download in tests)",
)
def test_the_real_reranker_prefers_the_passage_that_answers() -> None:
    reranker = CrossEncoderReranker(
        "knowrix/ms-marco-MiniLM-L-6-v2-int8", cache_dir=BACKEND / ".models"
    )
    answer, other = reranker.score(
        "How long are refresh tokens valid?",
        [
            "Refresh tokens are valid for 7 days and are rotated on every use.",
            "Uploaded files may be at most 25 MB.",
        ],
    )
    assert answer > other
