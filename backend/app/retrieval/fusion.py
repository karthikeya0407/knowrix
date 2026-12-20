"""Combining ranked result lists from several retrievers into one (hybrid search, TD-081).

Two methods, both merging duplicates (the same chunk found by several retrievers counts
once, with every retriever's contribution):

- **Reciprocal Rank Fusion (RRF):** score = Σ weight / (k + rank) over the lists that
  contain the item. Uses only ranks, so it needs no common score scale: dense cosine
  similarity (0–1) and BM25 (0 or more) cannot be compared directly (TD-080). A larger `k`
  flattens the difference between first and tenth place.
- **Weighted scores:** each list's scores are first normalised to 0–1 (min-max: the list's
  best becomes 1, its worst 0), then score = Σ weight × normalised score. Normalisation is
  relative to one result list, so it says nothing about absolute quality.

Pure functions: no database, no web framework, so the experiments fuse exactly as the
service does. Items are identified by a hashable key (the chunk ID in the service).
"""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

FusionMethod = Literal["rrf", "weighted"]
DEFAULT_RRF_K = 60


@dataclass(frozen=True)
class Ranked:
    """One item of a retriever's list: its key and the retriever's own score."""

    key: Hashable
    score: float


@dataclass(frozen=True)
class Contribution:
    """Where one retriever placed a fused item."""

    rank: int
    score: float


@dataclass(frozen=True)
class Fused:
    key: Hashable
    score: float
    # Retriever name → its rank (from 1) and own score, for the retrievers that found it.
    sources: dict[str, Contribution] = field(default_factory=dict)


def _check(weights: Mapping[str, float], lists: Mapping[str, Sequence[Ranked]]) -> None:
    unknown = set(lists) - set(weights)
    if unknown:
        raise ValueError(f"no weight for: {', '.join(sorted(unknown))}")
    if any(weight < 0 for weight in weights.values()):
        raise ValueError("weights cannot be negative")


def _contributions(
    lists: Mapping[str, Sequence[Ranked]],
) -> dict[Hashable, dict[str, Contribution]]:
    found: dict[Hashable, dict[str, Contribution]] = {}
    for name, items in lists.items():
        for rank, item in enumerate(items, start=1):
            # A list should not repeat a key; if it does, its first (best) place counts.
            found.setdefault(item.key, {}).setdefault(name, Contribution(rank, item.score))
    return found


def _ordered(scores: dict[Hashable, float], found: dict[Hashable, dict[str, Contribution]]):
    """Best fused score first; ties go to the item with the best single rank, then the key,
    so the order never depends on dictionary order."""

    def sort_key(key: Hashable):
        best_rank = min(contribution.rank for contribution in found[key].values())
        return (-scores[key], best_rank, str(key))

    return [Fused(key, round(scores[key], 8), found[key]) for key in sorted(scores, key=sort_key)]


def reciprocal_rank_fusion(
    lists: Mapping[str, Sequence[Ranked]],
    *,
    k: int = DEFAULT_RRF_K,
    weights: Mapping[str, float] | None = None,
) -> list[Fused]:
    """Fuse ranked lists with RRF. `weights` defaults to 1 for every list."""
    if k < 0:
        raise ValueError("k cannot be negative")
    weights = weights if weights is not None else dict.fromkeys(lists, 1.0)
    _check(weights, lists)
    found = _contributions(lists)
    scores = {
        key: sum(weights[name] / (k + c.rank) for name, c in sources.items())
        for key, sources in found.items()
    }
    return _ordered(scores, found)


def normalise(scores: Sequence[float]) -> list[float]:
    """Min-max to 0–1 within one list. A list whose scores are all equal becomes all 1."""
    if not scores:
        return []
    low, high = min(scores), max(scores)
    if high == low:
        return [1.0] * len(scores)
    return [(score - low) / (high - low) for score in scores]


def weighted_score_fusion(
    lists: Mapping[str, Sequence[Ranked]], *, weights: Mapping[str, float] | None = None
) -> list[Fused]:
    """Fuse lists by a weighted sum of min-max normalised scores. An item missing from a
    list gets 0 from it."""
    weights = weights if weights is not None else dict.fromkeys(lists, 1.0)
    _check(weights, lists)
    found = _contributions(lists)
    scores: dict[Hashable, float] = dict.fromkeys(found, 0.0)
    for name, items in lists.items():
        seen: set[Hashable] = set()
        for item, value in zip(items, normalise([i.score for i in items]), strict=True):
            if item.key not in seen:
                seen.add(item.key)
                scores[item.key] += weights[name] * value
    return _ordered(scores, found)


def fuse(
    lists: Mapping[str, Sequence[Ranked]],
    *,
    method: FusionMethod = "rrf",
    k: int = DEFAULT_RRF_K,
    weights: Mapping[str, float] | None = None,
) -> list[Fused]:
    if method == "rrf":
        return reciprocal_rank_fusion(lists, k=k, weights=weights)
    if method == "weighted":
        return weighted_score_fusion(lists, weights=weights)
    raise ValueError(f"unknown fusion method: {method}")
