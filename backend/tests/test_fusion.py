"""Fusing ranked lists (hybrid search): RRF and weighted scores, checked against values worked
out by hand, plus the hybrid request's validation."""

import pytest
from pydantic import ValidationError

from app.retrieval.fusion import (
    Contribution,
    Ranked,
    fuse,
    normalise,
    reciprocal_rank_fusion,
    weighted_score_fusion,
)
from app.schemas.search import HybridSearchRequest

DENSE = [Ranked("a", 0.9), Ranked("b", 0.8), Ranked("c", 0.7)]
SPARSE = [Ranked("c", 12.0), Ranked("d", 6.0), Ranked("a", 3.0)]


def test_rrf_adds_one_over_k_plus_rank_from_each_list() -> None:
    fused = reciprocal_rank_fusion({"dense": DENSE, "sparse": SPARSE}, k=60)
    scores = {item.key: item.score for item in fused}

    assert scores["a"] == pytest.approx(1 / 61 + 1 / 63)
    assert scores["c"] == pytest.approx(1 / 63 + 1 / 61)
    assert scores["b"] == pytest.approx(1 / 62)
    assert scores["d"] == pytest.approx(1 / 62)
    # a and c tie; a's best single rank (1 in dense) equals c's (1 in sparse), so the key
    # decides. b and d tie the same way. The order never depends on dictionary order.
    assert [item.key for item in fused] == ["a", "c", "b", "d"]


def test_duplicates_become_one_result_with_every_source() -> None:
    fused = reciprocal_rank_fusion({"dense": DENSE, "sparse": SPARSE})
    by_key = {item.key: item for item in fused}

    assert len(fused) == 4
    assert by_key["a"].sources == {
        "dense": Contribution(rank=1, score=0.9),
        "sparse": Contribution(rank=3, score=3.0),
    }
    assert set(by_key["d"].sources) == {"sparse"}


def test_a_list_repeating_an_item_counts_its_best_place_once() -> None:
    fused = reciprocal_rank_fusion({"dense": [Ranked("a", 0.9), Ranked("a", 0.1)]}, k=0)
    assert [(item.key, item.score) for item in fused] == [("a", 1.0)]


def test_weights_and_k_change_the_order() -> None:
    sparse_first = reciprocal_rank_fusion(
        {"dense": DENSE, "sparse": SPARSE}, weights={"dense": 1.0, "sparse": 2.0}
    )
    assert sparse_first[0].key == "c"
    # k = 0: first place is worth twice second place.
    assert reciprocal_rank_fusion({"dense": DENSE}, k=0)[1].score == pytest.approx(0.5)


def test_bad_fusion_settings_are_refused() -> None:
    with pytest.raises(ValueError, match="no weight"):
        reciprocal_rank_fusion({"dense": DENSE, "sparse": SPARSE}, weights={"dense": 1.0})
    with pytest.raises(ValueError, match="negative"):
        reciprocal_rank_fusion({"dense": DENSE}, weights={"dense": -1.0})
    with pytest.raises(ValueError, match="negative"):
        reciprocal_rank_fusion({"dense": DENSE}, k=-1)
    with pytest.raises(ValueError, match="unknown fusion method"):
        fuse({"dense": DENSE}, method="max")  # type: ignore[arg-type]


def test_scores_are_normalised_within_one_list() -> None:
    assert normalise([12.0, 6.0, 3.0]) == pytest.approx([1.0, 1 / 3, 0.0])
    assert normalise([0.5, 0.5]) == [1.0, 1.0]
    assert normalise([]) == []


def test_weighted_fusion_sums_normalised_scores() -> None:
    fused = weighted_score_fusion(
        {"dense": DENSE, "sparse": SPARSE}, weights={"dense": 0.5, "sparse": 0.5}
    )
    scores = {item.key: item.score for item in fused}

    # dense normalised: a 1, b 0.5, c 0; sparse normalised: c 1, d 1/3, a 0.
    assert scores == pytest.approx({"a": 0.5, "b": 0.25, "c": 0.5, "d": 1 / 6})
    assert [item.key for item in fused] == ["a", "c", "b", "d"]
    assert fuse({"dense": DENSE, "sparse": SPARSE}, method="weighted")[0].score == 1.0


def test_empty_lists_fuse_to_nothing() -> None:
    assert reciprocal_rank_fusion({"dense": [], "sparse": []}) == []
    assert weighted_score_fusion({"dense": []}) == []


def test_hybrid_requests_are_checked() -> None:
    request = HybridSearchRequest(query=" receipts ", fusion={"method": "weighted"})
    assert request.query == "receipts"
    assert request.fusion is not None and request.fusion.rrf_k is None
    for bad in [
        {"query": " "},
        {"query": "x", "retriever": "dense"},
        {"query": "x", "min_score": 0.5},
        {"query": "x", "fusion": {"method": "max"}},
        {"query": "x", "fusion": {"rrf_k": -1}},
        {"query": "x", "fusion": {"candidates": 51}},
        {"query": "x", "fusion": {"dense_weight": 11}},
        {"query": "x", "fusion": {"dense_weight": 0, "sparse_weight": 0}},
        {"query": "x", "fusion": {"k": 60}},
    ]:
        with pytest.raises(ValidationError):
            HybridSearchRequest(**bad)
