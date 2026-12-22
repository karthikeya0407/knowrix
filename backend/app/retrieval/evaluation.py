"""Scoring retrieval against a question set whose answers are marked in the documents.

A question's **evidence** is one or more exact quotes from the corpus: the passages that answer
it. They are located in each document's text, so relevance does not depend on how the text was
chunked: a result counts as relevant when it covers at least half of an evidence passage.
That lets different chunking settings and models be compared on the same questions.

Per question (binary relevance, see `app.retrieval.metrics`):

- Precision@K: share of the top K results that cover some evidence.
- Recall@K: share of the evidence passages covered by the top K results.
- MRR: 1 / rank of the first result covering evidence.
- NDCG@K: a gain at each rank that covers a passage not covered higher up, against the best
  order (one passage per rank from rank 1).
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.retrieval.metrics import mean, ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank

DEFAULT_KS = (1, 3, 5, 10)
# A result is relevant when it covers at least this share of an evidence passage.
MIN_EVIDENCE_OVERLAP = 0.5


@dataclass(frozen=True)
class Evidence:
    file: str
    quote: str


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    evidence: tuple[Evidence, ...]
    tags: tuple[str, ...] = ()
    # False for a question the corpus does not answer (abstention, Phase 13): no evidence.
    answerable: bool = True


@dataclass(frozen=True)
class Dataset:
    name: str
    version: str
    corpus: dict
    questions: tuple[Question, ...]
    # The default for its questions; a question can say otherwise (Phase 14).
    answerable: bool = True


@dataclass(frozen=True)
class Span:
    """A stretch of one file's text: an evidence passage or a retrieved chunk."""

    file: str
    start: int
    end: int


class DatasetError(ValueError):
    """The question set is malformed or does not match the corpus."""


def load_dataset(path: Path) -> Dataset:
    data = json.loads(path.read_text(encoding="utf-8"))
    answerable = bool(data.get("answerable", True))
    questions = tuple(
        Question(
            id=item["id"],
            question=item["question"],
            evidence=tuple(Evidence(e["file"], e["quote"]) for e in item["evidence"]),
            tags=tuple(item.get("tags", ())),
            answerable=bool(item.get("answerable", answerable)),
        )
        for item in data["questions"]
    )
    ids = [question.id for question in questions]
    if len(set(ids)) != len(ids):
        raise DatasetError("question ids must be unique")
    for question in questions:
        if not question.question.strip():
            raise DatasetError(f"{question.id}: a question needs text")
        if question.answerable and not question.evidence:
            raise DatasetError(f"{question.id}: a question needs evidence")
        if not question.answerable and question.evidence:
            raise DatasetError(f"{question.id}: an unanswerable question has no evidence")
    return Dataset(
        data["name"], str(data["version"]), data.get("corpus", {}), questions, answerable
    )


def locate(text: str, quote: str) -> list[tuple[int, int]]:
    """Every place `quote` occurs in `text`, ignoring differences in white space."""
    words = quote.split()
    if not words:
        return []
    pattern = r"\s+".join(re.escape(word) for word in words)
    return [(match.start(), match.end()) for match in re.finditer(pattern, text)]


def evidence_spans(dataset: Dataset, texts: Mapping[str, str]) -> dict[str, list[Span]]:
    """Each question's evidence located in the corpus texts (keyed by file path). Every quote
    must occur exactly once in its file, so the answer's place is never ambiguous."""
    spans: dict[str, list[Span]] = {}
    problems = []
    for question in dataset.questions:
        found = []
        for evidence in question.evidence:
            if evidence.file not in texts:
                problems.append(f"{question.id}: file {evidence.file!r} is not in the corpus")
                continue
            places = locate(texts[evidence.file], evidence.quote)
            if len(places) != 1:
                problems.append(
                    f"{question.id}: quote found {len(places)} times in {evidence.file}"
                )
                continue
            found.append(Span(evidence.file, *places[0]))
        spans[question.id] = found
    if problems:
        raise DatasetError("; ".join(problems))
    return spans


def covered_evidence(result: Span, evidence: Sequence[Span]) -> set[int]:
    """Indices of the evidence passages this result covers (at least half of each)."""
    covered = set()
    for index, span in enumerate(evidence):
        if span.file != result.file:
            continue
        overlap = min(result.end, span.end) - max(result.start, span.start)
        if overlap >= MIN_EVIDENCE_OVERLAP * (span.end - span.start):
            covered.add(index)
    return covered


def score_question(
    results: Sequence[Span], evidence: Sequence[Span], ks: Iterable[int] = DEFAULT_KS
) -> dict[str, float]:
    """Metrics for one question from its ranked results (best first)."""
    covered = [covered_evidence(result, evidence) for result in results]
    relevant = [bool(found) for found in covered]
    # A gain only where a passage is covered for the first time.
    seen: set[int] = set()
    new = []
    for found in covered:
        new.append(bool(found - seen))
        seen |= found
    scores = {"mrr": reciprocal_rank(relevant)}
    for k in ks:
        found_by_k = set().union(*covered[:k]) if covered[:k] else set()
        scores[f"recall@{k}"] = recall_at_k(len(found_by_k), len(evidence))
        scores[f"precision@{k}"] = precision_at_k(relevant, k)
        scores[f"ndcg@{k}"] = ndcg_at_k(new, k, len(evidence))
    return scores


def average(per_question: Sequence[Mapping[str, float]]) -> dict[str, float]:
    """The mean of every metric over the questions."""
    if not per_question:
        return {}
    return {name: mean([scores[name] for scores in per_question]) for name in per_question[0]}
