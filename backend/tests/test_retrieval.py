"""Retrieval without a database: metrics, evidence matching, scores, request checks, and the
question set itself."""

import json
import math
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.chunking.engine import whole_text
from app.retrieval.dense import similarity_score
from app.retrieval.evaluation import (
    Dataset,
    DatasetError,
    Evidence,
    Question,
    Span,
    average,
    covered_evidence,
    evidence_spans,
    load_dataset,
    locate,
    score_question,
)
from app.retrieval.metrics import (
    mean,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.schemas.search import SearchRequest

BACKEND = Path(__file__).resolve().parents[1]
DATASET = BACKEND / "evaluation" / "datasets" / "knowrix_docs_v1.json"
KEYWORDS = BACKEND / "evaluation" / "datasets" / "knowrix_keywords_v1.json"

# --- metrics ------------------------------------------------------------------------------


def test_precision_counts_relevant_results_in_the_top_k() -> None:
    assert precision_at_k([True, False, True, False], 2) == 0.5
    assert precision_at_k([True, False, True, False], 4) == 0.5
    # Fewer results than K still divide by K.
    assert precision_at_k([True], 5) == 0.2


def test_recall_is_the_share_of_relevant_items_found() -> None:
    assert recall_at_k(1, 2) == 0.5
    assert recall_at_k(0, 3) == 0.0
    with pytest.raises(ValueError, match="at least one"):
        recall_at_k(0, 0)
    with pytest.raises(ValueError, match="between 0"):
        recall_at_k(3, 2)


def test_reciprocal_rank_uses_the_first_relevant_result() -> None:
    assert reciprocal_rank([False, False, True, True]) == pytest.approx(1 / 3)
    assert reciprocal_rank([True]) == 1.0
    assert reciprocal_rank([False, False]) == 0.0


def test_ndcg_rewards_relevant_results_near_the_top() -> None:
    assert ndcg_at_k([True, False, False], 3, ideal=1) == 1.0
    # One relevant item found at rank 2 instead of 1: 1/log2(3).
    assert ndcg_at_k([False, True], 2, ideal=1) == pytest.approx(1 / math.log2(3))
    # Two relevant items, one found at rank 1: 1 / (1 + 1/log2(3)).
    assert ndcg_at_k([True, False], 2, ideal=2) == pytest.approx(1 / (1 + 1 / math.log2(3)))
    assert ndcg_at_k([False, False], 2, ideal=1) == 0.0
    with pytest.raises(ValueError, match="K must"):
        ndcg_at_k([True], 0, ideal=1)


def test_mean_is_rounded_and_empty_is_zero() -> None:
    assert mean([1, 0, 0]) == 0.3333
    assert mean([]) == 0.0


# --- evidence and scoring -----------------------------------------------------------------


def test_quotes_are_found_whatever_the_line_breaks() -> None:
    text = "Holidays need\n  two weeks notice. Holidays need two weeks notice."
    found = locate(text, "need two  weeks")
    assert [text[start:end] for start, end in found] == ["need\n  two weeks", "need two weeks"]
    assert locate(text, "three weeks") == []
    assert locate(text, "   ") == []


def _dataset(*evidence: Evidence) -> Dataset:
    return Dataset("test", "1", {}, (Question("q1", "When?", tuple(evidence)),))


def test_every_quote_must_occur_exactly_once_in_its_file() -> None:
    texts = {"a.md": "one two three. one two."}
    spans = evidence_spans(_dataset(Evidence("a.md", "two three")), texts)
    assert spans == {"q1": [Span("a.md", 4, 13)]}
    for evidence, problem in [
        (Evidence("a.md", "one two"), "found 2 times"),
        (Evidence("a.md", "four"), "found 0 times"),
        (Evidence("b.md", "one"), "not in the corpus"),
    ]:
        with pytest.raises(DatasetError, match=problem):
            evidence_spans(_dataset(evidence), texts)


def test_a_result_covers_evidence_when_it_holds_at_least_half_of_it() -> None:
    evidence = [Span("a.md", 100, 200), Span("b.md", 0, 10)]
    assert covered_evidence(Span("a.md", 0, 150), evidence) == {0}  # 50 of 100 characters
    assert covered_evidence(Span("a.md", 0, 149), evidence) == set()
    assert covered_evidence(Span("a.md", 120, 180), evidence) == {0}  # 60 of 100, inside
    assert covered_evidence(Span("a.md", 160, 400), evidence) == set()  # 40 of 100
    assert covered_evidence(Span("b.md", 0, 10), evidence) == {1}
    assert covered_evidence(Span("c.md", 0, 999), evidence) == set()


def test_question_scores_worked_out_by_hand() -> None:
    evidence = [Span("a.md", 0, 10), Span("b.md", 0, 10)]
    results = [
        Span("c.md", 0, 50),  # rank 1: nothing
        Span("a.md", 0, 50),  # rank 2: first passage
        Span("a.md", 0, 20),  # rank 3: first passage again (relevant, no new gain)
        Span("b.md", 5, 60),  # rank 4: covers 5 of 10 → second passage
    ]
    scores = score_question(results, evidence, ks=(1, 3, 5))

    assert scores["mrr"] == 0.5
    assert scores["recall@1"] == 0.0
    assert scores["recall@3"] == 0.5
    assert scores["recall@5"] == 1.0
    assert scores["precision@3"] == pytest.approx(2 / 3)
    assert scores["precision@5"] == pytest.approx(3 / 5)
    best = 1 + 1 / math.log2(3)
    assert scores["ndcg@5"] == pytest.approx((1 / math.log2(3) + 1 / math.log2(5)) / best)


def test_scores_are_averaged_over_questions() -> None:
    assert average([{"mrr": 1.0}, {"mrr": 0.0}]) == {"mrr": 0.5}
    assert average([]) == {}


def test_a_dataset_with_repeated_ids_is_refused(tmp_path: Path) -> None:
    question = {"id": "q1", "question": "Why?", "evidence": [{"file": "a.md", "quote": "x"}]}
    path = tmp_path / "set.json"
    path.write_text(json.dumps({"name": "n", "version": 1, "questions": [question, question]}))
    with pytest.raises(DatasetError, match="unique"):
        load_dataset(path)


def test_the_question_set_is_well_formed() -> None:
    dataset = load_dataset(DATASET)

    assert (dataset.name, dataset.version, dataset.corpus["commit"]) == (
        "knowrix-docs-retrieval",
        "1",
        "f0aabfe",
    )
    assert len(dataset.questions) == 45
    assert all(question.tags and question.evidence for question in dataset.questions)

    keywords = load_dataset(KEYWORDS)
    assert (keywords.name, keywords.version, keywords.corpus["commit"]) == (
        "knowrix-docs-keywords",
        "1",
        "f0aabfe",
    )
    assert len(keywords.questions) == 25
    assert all(question.tags and question.evidence for question in keywords.questions)


def test_every_evidence_quote_is_in_the_pinned_corpus(tmp_path: Path) -> None:
    """The questions match the documentation exactly as it was at the pinned commit."""
    from experiments.chunking_comparison import load_corpus

    git = shutil.which("git")
    commit = load_dataset(DATASET).corpus["commit"]
    archive = tmp_path / "docs.zip"
    if git is None:
        pytest.skip("git is not available")
    made = subprocess.run(  # noqa: S603 - fixed arguments, no user input
        [git, "archive", "--format=zip", "-o", str(archive), commit, "docs"],
        cwd=BACKEND.parent,
        capture_output=True,
        check=False,
    )
    if made.returncode != 0:
        pytest.skip(f"commit {commit} is not in this clone")
    with zipfile.ZipFile(archive) as files:
        files.extractall(tmp_path)

    texts = {name: whole_text(blocks) for name, blocks in load_corpus(tmp_path / "docs").items()}
    spans = evidence_spans(load_dataset(DATASET), texts)
    keyword_spans = evidence_spans(load_dataset(KEYWORDS), texts)

    assert load_dataset(KEYWORDS).corpus["commit"] == commit
    assert len(texts) == 23
    assert sum(len(found) for found in spans.values()) == 73
    assert sum(len(found) for found in keyword_spans.values()) == 35


# --- scores and requests ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("distance", "score"), [(0.0, 1.0), (0.25, 0.75), (1.0, 0.0), (1.5, 0.0), (-1e-7, 1.0)]
)
def test_cosine_distance_becomes_a_score_from_zero_to_one(distance: float, score: float) -> None:
    assert similarity_score(distance) == pytest.approx(score)


def test_search_requests_are_checked() -> None:
    request = SearchRequest(query="  holidays  ", filters={"content_types": ["text/markdown"]})
    assert request.query == "holidays"
    assert request.top_k is None
    for bad in [
        {"query": "   "},
        {"query": "x" * 1001},
        {"query": "x", "top_k": 0},
        {"query": "x", "top_k": 51},
        {"query": "x", "min_score": 1.5},
        {"query": "x", "filters": {"content_types": ["image/png"]}},
        {"query": "x", "filters": {"document_ids": []}},
        {"query": "x", "filters": {"owner_id": "someone"}},
        {"query": "x", "rerank": True},
        {"query": "x", "retriever": "hybrid"},
        {"query": "x", "retriever": "sparse", "min_score": 0.5},
    ]:
        with pytest.raises(ValidationError):
            SearchRequest(**bad)
    assert SearchRequest(query="x").retriever == "dense"
    assert SearchRequest(query="x", retriever="sparse").min_score is None
