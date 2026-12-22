"""Is run B better than run A, or is the difference just noise? (TD-085)

Both runs answered the same questions, so they are compared question by question: the mean of
the differences, and a 95% confidence interval from a paired bootstrap (the questions are
drawn again with replacement, 5,000 times, with a fixed seed, so the same runs always give the
same result). A metric *improved* or *regressed* only if the interval excludes 0; otherwise
there is *no clear change*, however good the averages look. With many metrics side by side,
about one in twenty crosses that line by chance.

Every metric here is "higher is better".
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

RESAMPLES = 5000
SEED = 14
# With fewer shared questions than this, an interval means little: no verdict is given.
MIN_QUESTIONS = 10

Verdict = Literal["improved", "regressed", "no_clear_change", "too_few_questions"]


@dataclass(frozen=True)
class MetricComparison:
    metric: str
    questions: int
    baseline: float
    candidate: float
    difference: float
    ci_low: float
    ci_high: float
    # Questions on which the candidate scored higher, lower, or the same.
    better: int
    worse: int
    same: int
    verdict: Verdict


def compare_metric(
    metric: str, baseline: Sequence[float], candidate: Sequence[float]
) -> MetricComparison:
    """`baseline[i]` and `candidate[i]` are the scores of the same question."""
    a = np.asarray(baseline, dtype=float)
    b = np.asarray(candidate, dtype=float)
    if a.shape != b.shape or a.size == 0:
        raise ValueError("both runs need a score for each of the same questions")
    differences = b - a
    draws = np.random.default_rng(SEED).integers(0, a.size, size=(RESAMPLES, a.size))
    low, high = np.percentile(differences[draws].mean(axis=1), [2.5, 97.5])
    if a.size < MIN_QUESTIONS:
        verdict: Verdict = "too_few_questions"
    elif low > 0:
        verdict = "improved"
    elif high < 0:
        verdict = "regressed"
    else:
        verdict = "no_clear_change"
    changed = np.abs(differences) > 1e-9
    return MetricComparison(
        metric=metric,
        questions=int(a.size),
        baseline=round(float(a.mean()), 4),
        candidate=round(float(b.mean()), 4),
        difference=round(float(differences.mean()), 4),
        ci_low=round(float(low), 4),
        ci_high=round(float(high), 4),
        better=int(np.sum(changed & (differences > 0))),
        worse=int(np.sum(changed & (differences < 0))),
        same=int(np.sum(~changed)),
        verdict=verdict,
    )


def compare_runs(
    baseline: Mapping[str, Mapping[str, float]], candidate: Mapping[str, Mapping[str, float]]
) -> list[MetricComparison]:
    """`{question id: {metric: score}}` for each run. Each metric is compared on the questions
    that have it in both runs."""
    shared = [question for question in baseline if question in candidate]
    names = sorted({name for question in shared for name in baseline[question]})
    comparisons = []
    for name in names:
        pairs = [
            (baseline[q][name], candidate[q][name])
            for q in shared
            if name in baseline[q] and name in candidate[q]
        ]
        if pairs:
            a, b = zip(*pairs, strict=True)
            comparisons.append(compare_metric(name, a, b))
    return comparisons


def changed_settings(baseline: Mapping[str, Any], candidate: Mapping[str, Any]) -> dict[str, list]:
    """Every setting that differs between two run configurations, as `[baseline, candidate]`."""
    a, b = _flat(baseline), _flat(candidate)
    return {k: [a.get(k), b.get(k)] for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)}


def _flat(config: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in config.items():
        if isinstance(value, Mapping):
            flat |= _flat(value, f"{prefix}{key}.")
        else:
            flat[f"{prefix}{key}"] = value
    return flat
