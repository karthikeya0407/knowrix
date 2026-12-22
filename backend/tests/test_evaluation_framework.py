"""The evaluation framework without a database: golden datasets, answer metrics, the run
summary, comparisons, the judge and run settings (Phase 14, TD-085)."""

import json
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.version import code_version
from app.evaluation import golden
from app.evaluation.compare import changed_settings, compare_metric, compare_runs
from app.evaluation.judge import (
    AnthropicJudge,
    CitationVerdict,
    Claim,
    FakeJudge,
    JudgedCitation,
    JudgeError,
    JudgeRequest,
    Statement,
    Verdict,
    citation_support,
    cosine,
    faithfulness,
    judge_message,
)
from app.evaluation.metrics import (
    citation_metrics,
    cites_evidence,
    context_metrics,
    percentile,
    summarise,
)
from app.generation.providers import LLMConfigurationError, LLMUnavailableError
from app.retrieval.evaluation import DatasetError, Span, load_dataset
from app.schemas.evaluation import DatasetCreateRequest, RunCreateRequest
from app.services.evaluation import is_simulated, run_settings, run_top_k

BACKEND = Path(__file__).resolve().parents[1]
DATASETS = BACKEND / "evaluation" / "datasets"
DATASET_ID = "0190a000-0000-7000-8000-000000000001"

# --- golden datasets ----------------------------------------------------------------------


def test_the_repository_datasets_load_with_answerable_per_question() -> None:
    answerable = load_dataset(DATASETS / "knowrix_docs_v1.json")
    unanswerable = load_dataset(DATASETS / "knowrix_unanswerable_v1.json")
    assert all(q.answerable and q.evidence for q in answerable.questions)
    assert all(not q.answerable and not q.evidence for q in unanswerable.questions)


def test_a_question_may_say_whether_it_is_answerable(tmp_path: Path) -> None:
    path = tmp_path / "mixed.json"
    questions = [
        {"id": "a", "question": "x?", "evidence": [{"file": "f.md", "quote": "y"}]},
        {"id": "b", "question": "z?", "answerable": False, "evidence": []},
    ]
    path.write_text(json.dumps({"name": "m", "version": 1, "questions": questions}))
    dataset = load_dataset(path)
    assert [q.answerable for q in dataset.questions] == [True, False]
    questions[1]["evidence"] = [{"file": "f.md", "quote": "y"}]
    path.write_text(json.dumps({"name": "m", "version": 1, "questions": questions}))
    with pytest.raises(DatasetError, match="unanswerable question has no evidence"):
        load_dataset(path)


def test_merged_items_round_trip_and_hash_stably() -> None:
    docs = load_dataset(DATASETS / "knowrix_docs_v1.json")
    unanswerable = load_dataset(DATASETS / "knowrix_unanswerable_v1.json")
    items = golden.merge([docs, unanswerable])
    assert len(items) == len(docs.questions) + len(unanswerable.questions)
    assert "set:knowrix-docs-unanswerable" in items[-1]["tags"]
    assert golden.content_hash(items) == golden.content_hash(json.loads(json.dumps(items)))
    changed = [dict(items[0], question="Something else?"), *items[1:]]
    assert golden.content_hash(changed) != golden.content_hash(items)

    stored = golden.from_items("golden", 1, items)
    first = stored.questions[0]
    assert first.id == docs.questions[0].id
    # Folders are dropped: documents are uploaded by file name.
    assert all("/" not in e.file for q in stored.questions for e in q.evidence)
    with pytest.raises(DatasetError, match="used by two datasets"):
        golden.merge([docs, docs])


def test_two_files_with_the_same_name_in_different_folders_are_refused() -> None:
    items = [
        {
            "id": "a",
            "question": "?",
            "answerable": True,
            "tags": [],
            "evidence": [
                {"file": "x/notes.md", "quote": "q"},
                {"file": "y/notes.md", "quote": "r"},
            ],
        },
    ]
    with pytest.raises(DatasetError, match="same file name"):
        golden.from_items("d", 1, items)


def test_dataset_requests_are_checked() -> None:
    good = {"id": "a", "question": "q?", "evidence": [{"file": "f.md", "quote": "x"}]}
    DatasetCreateRequest(name="set", questions=[good])
    bad = [
        {"name": "set", "questions": [good, good]},  # duplicate ids
        {"name": "set", "questions": [{"id": "a", "question": "q?"}]},  # no evidence
        {"name": "set", "questions": [dict(good, answerable=False)]},
        {"name": "set", "questions": [dict(good, question="   ")]},
        {"name": "set", "questions": []},
        {"name": "   ", "questions": [good]},
    ]
    for body in bad:
        with pytest.raises(ValidationError):
            DatasetCreateRequest(**body)


def test_run_requests_are_checked() -> None:
    RunCreateRequest(dataset_id=DATASET_ID, mode="answers", judge=True)
    RunCreateRequest(dataset_id=DATASET_ID, mode="retrieval", retriever="sparse")
    bad = [
        {"mode": "answers", "retriever": "dense"},
        {"mode": "retrieval", "judge": True},
        {"mode": "retrieval", "settings": {"effort": "high"}},
        {"mode": "retrieval", "settings": {"dense_weight": 0, "sparse_weight": 0}},
        {"mode": "answers", "max_cost_usd": 0},
        {"mode": "other"},
    ]
    for body in bad:
        with pytest.raises(ValidationError):
            RunCreateRequest(dataset_id=DATASET_ID, **body)


# --- answer metrics -----------------------------------------------------------------------


def test_context_precision_rewards_relevant_chunks_at_the_top() -> None:
    evidence = [Span("a.md", 100, 200), Span("b.md", 0, 50)]
    first = Span("a.md", 90, 210)
    other = Span("c.md", 0, 500)
    second = Span("b.md", 0, 60)
    assert context_metrics([first, other, second], evidence) == {
        "context_precision": pytest.approx((1 / 1 + 2 / 3) / 2),
        "context_recall": 1.0,
    }
    assert context_metrics([other, first], evidence) == {
        "context_precision": 0.5,
        "context_recall": 0.5,
    }
    assert context_metrics([], evidence) == {"context_precision": 0.0, "context_recall": 0.0}


def test_a_citation_quotes_evidence_when_they_share_half_of_the_shorter() -> None:
    evidence = [Span("a.md", 100, 300)]
    assert cites_evidence(Span("a.md", 150, 200), evidence)  # a sentence inside the passage
    assert cites_evidence(Span("a.md", 50, 400), evidence)  # a quote around the passage
    assert cites_evidence(Span("a.md", 250, 340), evidence)  # 50 of 90 shared
    assert not cites_evidence(Span("a.md", 280, 400), evidence)  # 20 of 120
    assert not cites_evidence(Span("b.md", 150, 200), evidence)


def test_citation_metrics_leave_out_what_does_not_apply() -> None:
    assert citation_metrics([True, False], valid=2, rejected=0, supported_share=0.8) == {
        "citation_validity": 1.0,
        "citation_correctness": 0.5,
        "citation_coverage": 0.8,
    }
    # A withheld answer: its citations all failed; nothing shown to compare.
    assert citation_metrics(None, valid=0, rejected=3, supported_share=None) == {
        "citation_validity": 0.0
    }
    assert citation_metrics(None, valid=0, rejected=0, supported_share=None) == {}


def test_the_summary_averages_only_where_a_metric_applies() -> None:
    def row(metrics, tags, answerable, abstained, failed=False, latency=10.0):
        return {
            "metrics": metrics,
            "tags": tags,
            "answerable": answerable,
            "abstained": abstained,
            "failed": failed,
            "judge_failed": False,
            "latency_ms": latency,
        }

    rows = [
        row({"abstention_accuracy": 1.0, "faithfulness": 0.5}, ["a"], True, False),
        row({"abstention_accuracy": 0.0}, ["a", "b"], True, True, latency=30.0),
        row({"abstention_accuracy": 1.0}, ["b"], False, True),
        row({}, ["b"], False, None, failed=True, latency=None),
    ]
    summary = summarise(rows)
    assert summary["metrics"]["abstention_accuracy"] == {"mean": 0.6667, "questions": 3}
    assert summary["metrics"]["faithfulness"] == {"mean": 0.5, "questions": 1}
    assert summary["questions"] == {"total": 4, "scored": 3, "failed": 1, "judge_failed": 0}
    assert summary["by_tag"]["b"]["questions"] == 2
    assert summary["abstention"] == {
        "answerable": 2,
        "answerable_withheld": 1,
        "unanswerable": 1,
        "unanswerable_withheld": 1,
    }
    assert summary["latency_ms"] == {"p50": 10.0, "p95": 30.0}
    assert percentile([5.0], 0.95) == 5.0


# --- comparisons --------------------------------------------------------------------------


def test_a_consistent_gain_is_an_improvement_and_noise_is_not() -> None:
    baseline = [0.5] * 20
    better = compare_metric("recall@5", baseline, [0.6] * 20)
    assert better.verdict == "improved" and better.difference == 0.1
    assert better.ci_low == pytest.approx(0.1) and (better.better, better.worse) == (20, 0)

    worse = compare_metric("mrr", baseline, [0.4] * 19 + [0.5])
    assert worse.verdict == "regressed" and worse.same == 1

    # Half the questions up, half down: the averages differ a little, the interval spans 0.
    mixed = compare_metric("mrr", [0.5] * 20, [1.0] * 10 + [0.1] * 10)
    assert mixed.verdict == "no_clear_change" and mixed.ci_low < 0 < mixed.ci_high

    few = compare_metric("mrr", [0.0] * 5, [1.0] * 5)
    assert few.verdict == "too_few_questions"
    # Same inputs, same interval (fixed seed).
    assert compare_metric("mrr", [0.5] * 20, [1.0] * 10 + [0.1] * 10) == mixed
    with pytest.raises(ValueError, match="same questions"):
        compare_metric("mrr", [1.0], [1.0, 0.0])


def test_runs_are_compared_on_the_questions_and_metrics_they_share() -> None:
    baseline = {f"q{i}": {"mrr": 0.5, "faithfulness": 1.0} for i in range(12)}
    candidate = {f"q{i}": {"mrr": 1.0} for i in range(1, 13)}
    [mrr] = compare_runs(baseline, candidate)
    assert mrr.metric == "mrr" and mrr.questions == 11 and mrr.verdict == "improved"


def test_changed_settings_lists_every_difference_in_nested_configs() -> None:
    a = {"retrieval": {"top_k": 8, "rerank": {"enabled": True}}, "mode": "answers"}
    b = {"retrieval": {"top_k": 8, "rerank": {"enabled": False}}, "mode": "answers", "x": 1}
    assert changed_settings(a, b) == {"retrieval.rerank.enabled": [True, False], "x": [None, 1]}


# --- the judge ----------------------------------------------------------------------------

VERDICT = Verdict(
    claims=[Claim(claim="a", supported=True), Claim(claim="b", supported=False)],
    citations=[
        CitationVerdict(number=1, supports=True),
        CitationVerdict(number=2, supports=False),
        CitationVerdict(number=9, supports=True),  # no such citation: ignored
    ],
    questions=["q"],
)


def test_judge_scores_follow_the_ragas_definitions() -> None:
    assert faithfulness(VERDICT) == 0.5
    assert citation_support(VERDICT, [1, 2, 3]) == 0.5
    assert faithfulness(Verdict(claims=[], citations=[], questions=[])) is None
    assert citation_support(VERDICT, []) is None
    assert cosine([1, 0], [1, 0]) == 1.0 and cosine([1, 0], [0, 1]) == 0.0
    assert cosine([0, 0], [1, 0]) == 0.0


def _request(question: str = "How many days?") -> JudgeRequest:
    return JudgeRequest(
        question=question,
        statements=(
            Statement("According to your documents, "),
            Statement(
                "Everyone gets 25 days of paid holiday each year.",
                (JudgedCitation(1, "Everyone gets 25 days of paid holiday each year."),),
            ),
        ),
        passages=("Everyone gets 25 days of paid holiday each year. Requests go to the lead.",),
    )


def test_the_judge_message_is_data_with_numbered_citations() -> None:
    message = json.loads(judge_message(_request()))
    assert message["question"] == "How many days?"
    assert message["answer"][1]["citations"] == [
        {"number": 1, "quote": "Everyone gets 25 days of paid holiday each year."}
    ]


@pytest.mark.anyio
async def test_the_stand_in_judge_uses_word_overlap() -> None:
    judgement = await FakeJudge().judge(_request())
    assert [c.supported for c in judgement.verdict.claims] == [True]
    assert [c.supports for c in judgement.verdict.citations] == [True]


class StubMessages:
    def __init__(self, result=None, error=None):
        self.calls, self.result, self.error = [], result, error

    async def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


def _parsed(stop_reason: str = "end_turn", parsed=VERDICT):
    usage = SimpleNamespace(
        input_tokens=1000,
        output_tokens=200,
        cache_read_input_tokens=None,
        cache_creation_input_tokens=0,
    )
    return SimpleNamespace(
        stop_reason=stop_reason, parsed_output=parsed, model="claude-opus-5-5", usage=usage
    )


def _judge(messages: StubMessages) -> AnthropicJudge:
    judge = AnthropicJudge("claude-opus-5-5", effort="low")
    judge._client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return judge


@pytest.mark.anyio
async def test_the_claude_judge_asks_for_structured_output_and_reads_it() -> None:
    messages = StubMessages(_parsed())
    judgement = await _judge(messages).judge(_request())
    call = messages.calls[0]
    assert call["output_format"] is Verdict
    assert call["output_config"] == {"effort": "low"}
    assert call["model"] == "claude-opus-5-5" and call["fallbacks"] == "default"
    assert "temperature" not in call and "thinking" not in call
    assert json.loads(call["messages"][0]["content"])["question"] == "How many days?"
    assert judgement.verdict == VERDICT and judgement.usage.input_tokens == 1000


@pytest.mark.anyio
async def test_the_claude_judge_reports_unusable_verdicts_and_api_errors() -> None:
    for message in (_parsed("refusal", None), _parsed("max_tokens", None)):
        with pytest.raises(JudgeError, match="no verdict"):
            await _judge(StubMessages(message)).judge(_request())
    try:
        Verdict.model_validate_json("{")
    except ValidationError as exc:
        broken = exc
    with pytest.raises(JudgeError, match="not valid JSON"):
        await _judge(StubMessages(error=broken)).judge(_request())

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    with pytest.raises(LLMUnavailableError):
        await _judge(StubMessages(error=anthropic.APITimeoutError(request=request))).judge(
            _request()
        )
    denied = anthropic.AuthenticationError(
        "invalid x-api-key", response=httpx2.Response(401, request=request), body=None
    )
    with pytest.raises(LLMConfigurationError):
        await _judge(StubMessages(error=denied)).judge(_request())


# --- run settings -------------------------------------------------------------------------


def test_run_settings_override_only_what_the_run_changes() -> None:
    settings = Settings(llm_provider="fake")
    request = RunCreateRequest(
        dataset_id=DATASET_ID,
        mode="answers",
        settings={"top_k": 5, "rerank_enabled": False, "effort": "high", "context_tokens": 900},
    )
    changed = run_settings(settings, request)
    assert (changed.chat_retrieval_top_k, changed.rerank_enabled) == (5, False)
    assert (changed.llm_effort, changed.chat_context_tokens) == ("high", 900)
    assert changed.search_rrf_k == settings.search_rrf_k
    assert settings.rerank_enabled  # the server's own settings are untouched
    retrieval = RunCreateRequest(dataset_id=DATASET_ID, mode="retrieval")
    assert run_top_k(settings, retrieval) == 10
    assert run_top_k(changed, request) == 5


def test_runs_with_stand_in_models_are_marked_simulated() -> None:
    real = Settings(llm_provider="anthropic")
    answers = RunCreateRequest(dataset_id=DATASET_ID, mode="answers")
    sparse = RunCreateRequest(dataset_id=DATASET_ID, mode="retrieval", retriever="sparse")
    assert not is_simulated(real, answers)
    assert is_simulated(real.model_copy(update={"llm_provider": "fake"}), answers)
    assert is_simulated(real.model_copy(update={"rerank_provider": "word-overlap"}), answers)
    assert not is_simulated(real.model_copy(update={"rerank_provider": "word-overlap"}), sparse)
    hashing = real.model_copy(update={"embedding_provider": "hashing"})
    assert not is_simulated(hashing, sparse)  # keyword search uses no model
    dense = RunCreateRequest(dataset_id=DATASET_ID, mode="retrieval", retriever="dense")
    assert is_simulated(hashing, dense)


def test_the_code_version_is_read_from_the_git_folder(tmp_path: Path) -> None:
    settings = Settings()
    assert code_version(settings, tmp_path) == {"version": settings.app_version, "commit": None}
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    (git / "packed-refs").write_text("# pack-refs\nabcdef1234567890 refs/heads/main\n")
    assert code_version(settings, tmp_path)["commit"] == "abcdef123456"
    (git / "refs" / "heads" / "main").write_text("0123456789abcdef0123\n")
    assert code_version(settings, tmp_path)["commit"] == "0123456789ab"
    pinned = Settings(git_commit="pinned")
    assert code_version(pinned, tmp_path)["commit"] == "pinned"
