"""Retrieval quality metrics for one question (binary relevance), and their averages.

Each function takes `relevant`: for every returned result in rank order, whether it is
relevant. Recall also needs how many relevant items exist in total, and NDCG how many could
fill the top K at best. Definitions follow the usual information-retrieval textbook ones:

- Precision@K: relevant results in the top K, divided by K.
- Recall@K: relevant items found in the top K, divided by all relevant items.
- Reciprocal rank: 1 / rank of the first relevant result (0 if none); its mean is MRR.
- NDCG@K: discounted gain (1 / log2(rank + 1) per relevant result) divided by the best gain
  possible with `ideal` relevant results.
"""

import math
from collections.abc import Sequence
from statistics import fmean


def precision_at_k(relevant: Sequence[bool], k: int) -> float:
    _check_k(k)
    return sum(relevant[:k]) / k


def recall_at_k(found_in_top_k: int, total_relevant: int) -> float:
    """`found_in_top_k` relevant items found among the top K results, out of
    `total_relevant`. A question with nothing relevant cannot be scored."""
    if total_relevant < 1:
        raise ValueError("recall needs at least one relevant item")
    if not 0 <= found_in_top_k <= total_relevant:
        raise ValueError("found must be between 0 and the number of relevant items")
    return found_in_top_k / total_relevant


def reciprocal_rank(relevant: Sequence[bool]) -> float:
    for rank, is_relevant in enumerate(relevant, start=1):
        if is_relevant:
            return 1 / rank
    return 0.0


def ndcg_at_k(relevant: Sequence[bool], k: int, ideal: int) -> float:
    """`ideal`: how many relevant results exist (only the first K of them count)."""
    _check_k(k)
    if ideal < 1:
        raise ValueError("NDCG needs at least one relevant item")
    gain = sum(1 / math.log2(rank + 1) for rank, hit in enumerate(relevant[:k], 1) if hit)
    best = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, ideal) + 1))
    return gain / best


def mean(values: Sequence[float]) -> float:
    return round(fmean(values), 4) if values else 0.0


def _check_k(k: int) -> None:
    if k < 1:
        raise ValueError("K must be at least 1")
