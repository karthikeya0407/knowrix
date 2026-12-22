"""Metrics for answers, measured without a language model, and the summary of a run.

Definitions follow Ragas where it defines the metric (TD-085). "Relevant" always means: covers
at least half of a passage marked as evidence in the golden dataset.

- **context_precision**: are the relevant chunks at the top of what the model read? The mean
  of precision@k over the ranks k that hold a relevant chunk (0 if none does).
- **context_recall**: the share of the evidence passages the context covers.
- **citation_validity**: the share of the model's citations that match their source exactly.
- **citation_correctness**: the share of the shown citations that quote marked evidence. A
  passage that answers the question but was not marked counts as wrong, so this is a lower
  bound.
- **citation_coverage**: the share of the answer's text that carries a valid citation.
- **abstention_accuracy**: 1 if an answerable question was answered or an unanswerable one was
  not, else 0.

A metric that does not apply to a question is left out (an abstained answer has no
citations), never counted as 0. `faithfulness`, `answer_relevance` and `citation_support` need
a judge: `app.evaluation.judge`.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from app.retrieval.evaluation import MIN_EVIDENCE_OVERLAP, Span, covered_evidence
from app.retrieval.metrics import mean


def context_metrics(context: Sequence[Span], evidence: Sequence[Span]) -> dict[str, float]:
    """`context`: the chunks the model read, in order. Needs at least one evidence passage."""
    covered = [covered_evidence(span, evidence) for span in context]
    hits = 0
    precisions = []
    for rank, found in enumerate(covered, start=1):
        if found:
            hits += 1
            precisions.append(hits / rank)
    return {
        "context_precision": sum(precisions) / len(precisions) if precisions else 0.0,
        "context_recall": len(set().union(*covered)) / len(evidence),
    }


def cites_evidence(quote: Span, evidence: Sequence[Span]) -> bool:
    """Whether a cited quote and a marked passage are the same place: they share at least half
    of the shorter one (a quote is often one sentence of a longer passage, or the reverse)."""
    for span in evidence:
        if span.file != quote.file:
            continue
        shared = min(quote.end, span.end) - max(quote.start, span.start)
        shorter = min(quote.end - quote.start, span.end - span.start)
        if shared > 0 and shared >= MIN_EVIDENCE_OVERLAP * shorter:
            return True
    return False


def citation_metrics(
    correct: Sequence[bool] | None, valid: int, rejected: int, supported_share: float | None
) -> dict[str, float]:
    """`correct`: for each shown citation, whether it quotes evidence (None: the question has
    no evidence to compare with). `supported_share`: None for an answer that was not shown."""
    scores: dict[str, float] = {}
    if valid + rejected:
        scores["citation_validity"] = valid / (valid + rejected)
    if correct:
        scores["citation_correctness"] = sum(correct) / len(correct)
    if supported_share is not None:
        scores["citation_coverage"] = supported_share
    return scores


def percentile(values: Sequence[float], share: float) -> float:
    """Nearest-rank percentile of a non-empty list."""
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, round(share * len(ordered) + 0.5) - 1))]


def summarise(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The run's result. Each row: `metrics`, `tags`, `answerable`, `abstained` (None in
    retrieval runs), `failed`, `judge_failed`, `latency_ms`."""
    scored = [row for row in rows if not row["failed"]]
    summary: dict[str, Any] = {
        "metrics": _means(scored),
        "questions": {
            "total": len(rows),
            "scored": len(scored),
            "failed": len(rows) - len(scored),
            "judge_failed": sum(bool(row["judge_failed"]) for row in rows),
        },
        "by_tag": {},
    }
    for tag in sorted({tag for row in scored for tag in row["tags"]}):
        members = [row for row in scored if tag in row["tags"]]
        summary["by_tag"][tag] = {"questions": len(members), "metrics": _means(members)}
    decided = [row for row in scored if row["abstained"] is not None]
    if decided:
        answerable = [row for row in decided if row["answerable"]]
        unanswerable = [row for row in decided if not row["answerable"]]
        summary["abstention"] = {
            "answerable": len(answerable),
            "answerable_withheld": sum(row["abstained"] for row in answerable),
            "unanswerable": len(unanswerable),
            "unanswerable_withheld": sum(row["abstained"] for row in unanswerable),
        }
    latencies = [row["latency_ms"] for row in scored if row["latency_ms"] is not None]
    if latencies:
        summary["latency_ms"] = {
            "p50": round(percentile(latencies, 0.5), 2),
            "p95": round(percentile(latencies, 0.95), 2),
        }
    return summary


def _means(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, float]]:
    """Each metric's mean over the questions it applies to, and how many those are."""
    names = sorted({name for row in rows for name in row["metrics"]})
    values = {name: [r["metrics"][name] for r in rows if name in r["metrics"]] for name in names}
    return {name: {"mean": mean(v), "questions": len(v)} for name, v in values.items()}
