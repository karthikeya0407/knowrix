"""Phase 14 end to end (TD-085): golden datasets, retrieval and answer runs, stored results,
comparisons, spending limits and access. Real database; stand-in embedding, reranking,
answering and judging models."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.evaluation.judge import FakeJudge, JudgeError
from app.generation.providers import FakeLLMProvider, LLMConfigurationError
from app.main import create_app
from app.models import EvaluationRun, EvaluationRunStatus, Role, User
from app.services.evaluation import INTERRUPTED, NOT_CONFIGURED, recover_interrupted_runs

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1/evaluation"

HOLIDAYS = """# Holidays

Everyone gets 25 days of paid holiday each year. Holidays must be requested two weeks in
advance, and the team lead approves holiday requests within three working days.
"""
EXPENSES = """# Expenses

Travel costs are refunded within ten working days after the receipt is uploaded. Meals on
business trips are refunded up to 40 euros a day.
"""
THRESHOLDS = {"word-overlap-v1": {"abstain_below": 0.3, "weak_below": 0.6}}
QUESTIONS = [
    {
        "id": "h1",
        "question": "How many days of paid holiday does everyone get each year?",
        "evidence": [
            {"file": "policies/holidays.md", "quote": "Everyone gets 25 days of paid holiday"}
        ],
        "tags": ["holidays"],
    },
    {
        "id": "e1",
        "question": "When are travel costs refunded after the receipt is uploaded?",
        "evidence": [
            {
                "file": "expenses.md",
                "quote": "Travel costs are refunded within ten working days after the receipt",
            }
        ],
        "tags": ["expenses"],
    },
    {
        "id": "u1",
        "question": "Which payment provider charges the subscription fees?",
        "answerable": False,
        "tags": ["off-topic"],
    },
]


class FailingProvider(FakeLLMProvider):
    async def stream(self, request):
        raise LLMConfigurationError("no Anthropic credentials found")
        yield  # pragma: no cover


def _app(settings: Settings, upload_dir: Path, **models: Any) -> FastAPI:
    settings = settings.model_copy(
        update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8, **models.pop("update", {})}
    )
    models.setdefault("llm_provider", FakeLLMProvider())
    models.setdefault("judge", FakeJudge())
    application = create_app(settings, storage=LocalFileStorage(upload_dir), **models)

    async def promote(email: str, session: SessionDep) -> None:
        role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=role))
        await session.commit()

    async def add_running_run(dataset_id: uuid.UUID, session: SessionDep) -> dict:
        run = EvaluationRun(
            dataset_id=dataset_id, mode="retrieval", status=EvaluationRunStatus.RUNNING
        )
        session.add(run)
        await session.commit()
        return {"id": str(run.id)}

    application.add_api_route("/test/promote/{email}", promote, methods=["POST"])
    application.add_api_route("/test/running/{dataset_id}", add_running_run, methods=["POST"])
    return application


def _client(application: FastAPI) -> TestClient:
    return TestClient(application, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> Iterator[TestClient]:
    application = _app(
        test_settings, tmp_path / "uploads", update={"evidence_thresholds": THRESHOLDS}
    )
    with _client(application) as test:
        yield test


def _login(client: TestClient, admin: bool = True) -> dict[str, str]:
    email = f"eval-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    if admin:
        client.post(f"/test/promote/{email}")
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, content: str) -> None:
    response = client.post(
        "/api/v1/documents/upload", headers=headers, files={"file": (name, content.encode())}
    )
    assert response.status_code == 201, response.text


def _dataset(client: TestClient, headers: dict, questions=QUESTIONS, name: str = "") -> dict:
    name = name or f"policies-{uuid.uuid4().hex[:8]}"
    response = client.post(
        f"{API}/datasets", headers=headers, json={"name": name, "questions": questions}
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


def _run(client: TestClient, headers: dict, **body: Any) -> dict:
    response = client.post(f"{API}/run", headers=headers, json=body)
    assert response.status_code == 202, response.text
    # Background tasks finish before the test client returns.
    return client.get(f"{API}/runs/{response.json()['id']}", headers=headers).json()


@pytest.fixture
def admin(client: TestClient) -> dict[str, Any]:
    headers = _login(client)
    _upload(client, headers, "holidays.md", HOLIDAYS)
    _upload(client, headers, "expenses.md", EXPENSES)
    return {"headers": headers, "dataset": _dataset(client, headers)}


def test_datasets_are_versioned_and_never_stored_twice(client: TestClient) -> None:
    headers = _login(client)
    name = f"set-{uuid.uuid4().hex[:8]}"
    first = _dataset(client, headers, name=name)
    assert (first["version"], first["questions"], first["unanswerable"]) == (1, 3, 1)
    again = client.post(
        f"{API}/datasets", headers=headers, json={"name": name, "questions": QUESTIONS}
    )
    assert again.status_code == 200 and again.json()["id"] == first["id"]
    second = _dataset(client, headers, QUESTIONS[:2], name=name)
    assert second["version"] == 2 and second["content_hash"] != first["content_hash"]

    detail = client.get(f"{API}/datasets/{first['id']}", headers=headers).json()
    assert detail["items"][2] == {**QUESTIONS[2], "evidence": []}
    listed = client.get(f"{API}/datasets", headers=headers, params={"limit": 100}).json()
    assert {first["id"], second["id"]} <= {d["id"] for d in listed["items"]}
    missing = client.get(f"{API}/datasets/{uuid.uuid4()}", headers=headers)
    assert missing.status_code == 404


def test_evaluation_is_for_administrators_only(client: TestClient, admin: dict) -> None:
    user = _login(client, admin=False)
    for method, path in [
        ("get", f"{API}/datasets"),
        ("get", f"{API}/runs"),
        ("get", f"{API}/runs/{uuid.uuid4()}"),
        ("post", f"{API}/datasets"),
        ("post", f"{API}/run"),
    ]:
        response = getattr(client, method)(path, headers=user)
        assert response.status_code == 403, path
    assert client.get(f"{API}/runs").status_code == 401


def test_a_retrieval_run_scores_the_ranking_per_question(client: TestClient, admin: dict) -> None:
    headers = admin["headers"]
    run = _run(
        client,
        headers,
        dataset_id=admin["dataset"]["id"],
        mode="retrieval",
        retriever="sparse",
        label="bm25",
    )
    assert run["status"] == "succeeded", run
    assert run["questions"] == run["questions_done"] == 3
    assert run["simulated"] is False and run["cost_usd"] == 0
    metrics = run["metrics"]["metrics"]
    assert metrics["recall@5"] == {"mean": 1.0, "questions": 2}  # the unanswerable one has none
    assert metrics["mrr"]["mean"] == 1.0
    assert set(metrics) >= {"precision@5", "ndcg@10", "recall@10"}
    assert run["metrics"]["by_tag"]["holidays"]["questions"] == 1
    assert run["config"]["retrieval"]["retriever"] == "sparse"
    assert run["config"]["dataset"]["hash"] == admin["dataset"]["content_hash"]
    assert {d["file"] for d in run["corpus"]["documents"]} == {"holidays.md", "expenses.md"}
    assert len(run["corpus"]["fingerprint"]) == 64

    results = client.get(f"{API}/runs/{run['id']}/results", headers=headers).json()
    assert [r["question_id"] for r in results["items"]] == ["h1", "e1", "u1"]
    first = results["items"][0]
    assert first["details"]["results"][0]["file"] == "holidays.md"
    assert first["abstained"] is None and first["latency_ms"] > 0
    assert results["items"][2]["metrics"] == {}


def test_an_answer_run_scores_context_citations_abstention_and_judge(
    client: TestClient, admin: dict
) -> None:
    headers = admin["headers"]
    run = _run(client, headers, dataset_id=admin["dataset"]["id"], mode="answers", judge=True)
    assert run["status"] == "succeeded", run
    assert run["simulated"] is True  # stand-in models: the numbers only show the code works
    assert run["config"]["answers"]["prompt_version"] == "answer-v2"
    assert run["config"]["judge"]["prompt_version"] == "judge-v1"
    summary = run["metrics"]
    assert summary["abstention"] == {
        "answerable": 2,
        "answerable_withheld": 0,
        "unanswerable": 1,
        "unanswerable_withheld": 1,
    }
    metrics = summary["metrics"]
    assert metrics["abstention_accuracy"] == {"mean": 1.0, "questions": 3}
    assert metrics["context_recall"]["mean"] == 1.0
    for name in ("citation_validity", "citation_correctness", "citation_coverage"):
        assert metrics[name]["questions"] == 2, name
    for name in ("faithfulness", "citation_support", "answer_relevance"):
        assert metrics[name]["questions"] == 2, name

    items = client.get(f"{API}/runs/{run['id']}/results", headers=headers).json()["items"]
    answered, _, withheld = items
    assert answered["abstained"] is False and answered["details"]["status"] == "answered"
    assert answered["details"]["citations"][0]["file"] == "holidays.md"
    assert answered["details"]["citations"][0]["correct"] is True
    assert answered["details"]["judge"]["claims"]
    assert withheld["abstained"] is True
    assert withheld["details"]["abstention"] == "low_relevance"
    assert "judge" not in withheld["details"] and withheld["cost_usd"] == 0


def test_runs_are_compared_question_by_question(client: TestClient, admin: dict) -> None:
    headers = admin["headers"]
    dataset = admin["dataset"]["id"]
    dense = _run(client, headers, dataset_id=dataset, mode="retrieval", retriever="dense")
    sparse = _run(client, headers, dataset_id=dataset, mode="retrieval", retriever="sparse")
    response = client.get(
        f"{API}/compare",
        headers=headers,
        params={"baseline": dense["id"], "candidate": sparse["id"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["changed_settings"]["retrieval.retriever"] == ["dense", "sparse"]
    mrr = next(m for m in body["metrics"] if m["metric"] == "mrr")
    assert mrr["questions"] == 2 and mrr["verdict"] == "too_few_questions"
    assert any("stand-in" in w for w in body["warnings"])  # the hashing embedder

    other = _dataset(client, headers, QUESTIONS[:2])
    third = _run(client, headers, dataset_id=other["id"], mode="retrieval", retriever="sparse")
    mismatch = client.get(
        f"{API}/compare",
        headers=headers,
        params={"baseline": sparse["id"], "candidate": third["id"]},
    )
    assert mismatch.status_code == 422
    listed = client.get(f"{API}/runs", headers=headers, params={"dataset_id": dataset}).json()
    assert {r["id"] for r in listed["items"]} == {dense["id"], sparse["id"]}


def test_a_run_needs_evidence_that_matches_the_documents(client: TestClient, admin: dict) -> None:
    headers = admin["headers"]
    wrong = [dict(QUESTIONS[0], evidence=[{"file": "holidays.md", "quote": "thirty days"}])]
    dataset = _dataset(client, headers, wrong)
    response = client.post(
        f"{API}/run", headers=headers, json={"dataset_id": dataset["id"], "mode": "retrieval"}
    )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "invalid_request"
    assert "found 0 times" in body["details"][0]["problem"]

    subset = client.post(
        f"{API}/run",
        headers=headers,
        json={"dataset_id": admin["dataset"]["id"], "mode": "retrieval", "question_ids": ["nope"]},
    )
    assert subset.status_code == 422
    one = _run(
        client, headers, dataset_id=admin["dataset"]["id"], mode="retrieval", question_ids=["e1"]
    )
    assert one["questions"] == 1 and one["status"] == "succeeded"


def test_only_one_run_at_a_time_and_interrupted_runs_are_failed(
    client: TestClient, admin: dict, test_settings: Settings
) -> None:
    headers = admin["headers"]
    dataset = admin["dataset"]["id"]
    running = client.post(f"/test/running/{dataset}").json()["id"]
    busy = client.post(
        f"{API}/run", headers=headers, json={"dataset_id": dataset, "mode": "retrieval"}
    )
    assert busy.status_code == 409

    factory = client.app.state.database.session_factory
    assert client.portal.call(recover_interrupted_runs, factory) >= 1
    run = client.get(f"{API}/runs/{running}", headers=headers).json()
    assert run["status"] == "failed" and run["error_message"] == INTERRUPTED


def test_paid_runs_need_a_spending_limit_and_stop_at_it(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    # A "paid" provider whose answers cost 1 dollar each (the stand-in, with a price).
    prices = {"fake-llm-v1": {"input": 1_000_000.0 / 300, "output": 0.0}}
    application = _app(
        test_settings,
        tmp_path / "uploads",
        update={
            "llm_provider": "anthropic",
            "llm_prices": prices,
            "evidence_thresholds": THRESHOLDS,
            "evaluation_max_cost_usd": 2.0,
        },
    )
    with _client(application) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        _upload(client, headers, "expenses.md", EXPENSES)
        dataset = _dataset(client, headers)["id"]
        body = {"dataset_id": dataset, "mode": "answers"}
        no_limit = client.post(f"{API}/run", headers=headers, json=body)
        assert no_limit.status_code == 422 and "max_cost_usd" in no_limit.json()["error"]["message"]
        too_high = client.post(f"{API}/run", headers=headers, json={**body, "max_cost_usd": 3})
        assert too_high.status_code == 422

        run = _run(client, headers, **body, max_cost_usd=0.5)
        assert run["status"] == "failed"
        assert run["error_message"] == "Stopped at the spending limit after 1 of 3 questions."
        assert run["questions_done"] == 1 and run["cost_usd"] >= 0.5


def test_a_model_without_credentials_stops_the_run(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    application = _app(test_settings, tmp_path / "uploads", llm_provider=FailingProvider())
    with _client(application) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        _upload(client, headers, "expenses.md", EXPENSES)
        dataset = _dataset(client, headers, QUESTIONS[:2])["id"]
        run = _run(client, headers, dataset_id=dataset, mode="answers")
        assert run["status"] == "failed" and run["error_message"] == NOT_CONFIGURED
        assert run["questions_done"] == 0


class TravelFailingJudge(FakeJudge):
    async def judge(self, request):
        if "travel" in request.question.lower():
            raise JudgeError("no verdict (stop reason refusal)")
        return await super().judge(request)


def test_a_judge_failure_is_counted_not_fatal(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    application = _app(
        test_settings,
        tmp_path / "uploads",
        judge=TravelFailingJudge(),
        update={"evidence_thresholds": THRESHOLDS},
    )
    with _client(application) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        _upload(client, headers, "expenses.md", EXPENSES)
        dataset = _dataset(client, headers, QUESTIONS[:2])
        run = _run(client, headers, dataset_id=dataset["id"], mode="answers", judge=True)
        assert run["status"] == "succeeded"
        assert run["metrics"]["questions"]["judge_failed"] == 1
        assert run["metrics"]["metrics"]["faithfulness"]["questions"] == 1
        items = client.get(f"{API}/runs/{run['id']}/results", headers=headers).json()["items"]
        assert items[1]["details"]["judge"] == {"error": "JudgeError"}


@pytest.mark.anyio
async def test_the_management_command_grants_and_revokes_administrator(session) -> None:
    from app.admin import RoleChangeError, set_role
    from app.models import AuditEvent

    role = await session.scalar(select(Role).where(Role.name == "user"))
    user = User(email=f"cli-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", role_id=role.id)
    session.add(user)
    await session.commit()

    assert await set_role(session, user.email.upper(), "administrator") == ("user", "administrator")
    assert await set_role(session, user.email, "administrator") == (
        "administrator",
        "administrator",
    )
    assert await set_role(session, user.email, "user") == ("administrator", "user")
    events = list(
        await session.scalars(
            select(AuditEvent)
            .where(AuditEvent.target_id == user.id)
            .order_by(AuditEvent.created_at)
        )
    )
    assert [e.details for e in events] == [
        {"from": "user", "to": "administrator", "via": "command"},
        {"from": "administrator", "to": "user", "via": "command"},
    ]
    with pytest.raises(RoleChangeError, match="No account"):
        await set_role(session, "nobody@example.com", "administrator")
    with pytest.raises(RoleChangeError, match="does not exist"):
        await set_role(session, user.email, "owner")
