"""Evaluation regression gate (Phase 19, TD-091): does a change make retrieval or answers worse?

Builds a temporary database (`knowrix_gate`, dropped at the end), runs the app in process with
the real embedding model and reranker (the stand-in answer model: no cost), uploads the corpus
through the API, stores the golden dataset and runs three evaluations through the evaluation
API: reranked retrieval (what answers use), hybrid retrieval, and answers (context and
abstention). Each run is compared question by question with the committed baseline
(`app.evaluation.compare`). The gate fails when a key metric's drop is both clear (its 95%
interval excludes 0) and at least `TOLERANCE`.

    uv run python -m experiments.evaluation_gate <folder>/docs            # check
    uv run python -m experiments.evaluation_gate <folder>/docs --write-baseline

The corpus is the `docs` folder at the commit the datasets name (`git archive f0aabfe docs`).
"""

import argparse
import asyncio
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

import psycopg
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql

from app.admin import set_role
from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.evaluation import golden
from app.evaluation.compare import compare_runs
from app.main import create_app
from app.retrieval.evaluation import load_dataset
from app.services.documents import ADMIN_ROLE

API = "/api/v1"
DATABASE = "knowrix_gate"
DATASETS = (
    "evaluation/datasets/knowrix_docs_v1.json",
    "evaluation/datasets/knowrix_keywords_v1.json",
    "evaluation/datasets/knowrix_unanswerable_v1.json",
)
BASELINE = Path("evaluation/baselines/gate.json")
RUNS = {
    "rerank": {"mode": "retrieval", "retriever": "rerank"},
    "hybrid": {"mode": "retrieval", "retriever": "hybrid"},
    "answers": {"mode": "answers"},
}
KEY_METRICS = {
    # Reranking's clear effect is on the top 3 (EXPERIMENT_LOG EXP-K-1).
    "rerank": ("recall@3", "ndcg@3", "recall@5", "recall@10", "mrr", "ndcg@10"),
    "hybrid": ("recall@5", "recall@10", "mrr", "ndcg@10"),
    "answers": ("abstention_accuracy", "context_recall", "context_precision"),
}
# A drop smaller than this never fails the gate, even if consistent (one question in 70 is 0.014).
TOLERANCE = 0.02


def gate_settings() -> Settings:
    return Settings(
        database_name=DATABASE,
        environment="test",
        llm_provider="fake",
        task_backend="inline",
        cache_backend="none",
        rate_limit_enabled=False,
        tracing_exporter="none",
        metrics_otlp_endpoint="",
        log_level="WARNING",
    )


def recreate_database(settings: Settings) -> psycopg.Connection:
    admin = psycopg.connect(
        host=settings.database_host,
        port=settings.database_port,
        user=settings.database_user,
        password=settings.database_password.get_secret_value(),
        dbname="postgres",
        autocommit=True,
    )
    name = sql.Identifier(DATABASE)
    admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
    admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
    config = Config()
    config.set_main_option("script_location", "alembic")
    os.environ["KNOWRIX_DATABASE_NAME"] = DATABASE
    command.upgrade(config, "head")
    return admin


def measure(folder: Path, settings: Settings) -> dict[str, Any]:
    datasets = [load_dataset(Path(path)) for path in DATASETS]
    items = golden.merge(datasets)
    output: dict[str, Any] = {"runs": {}}
    with tempfile.TemporaryDirectory() as uploads:
        app = create_app(settings, storage=LocalFileStorage(Path(uploads)))
        with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
            email = f"gate-{uuid.uuid4().hex[:8]}@example.com"
            password = uuid.uuid4().hex
            client.post(f"{API}/auth/register", json={"email": email, "password": password})

            async def promote() -> None:
                async with app.state.database.session_factory() as session:
                    await set_role(session, email, ADMIN_ROLE)

            client.portal.call(promote)
            token = client.post(f"{API}/auth/login", json={"email": email, "password": password})
            headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
            files = sorted(folder.rglob("*.md"))
            for path in files:
                response = client.post(
                    f"{API}/documents/upload",
                    headers=headers,
                    files={"file": (path.name, path.read_bytes())},
                )
                response.raise_for_status()
            print(f"{len(files)} documents uploaded and processed", flush=True)
            dataset = client.post(
                f"{API}/evaluation/datasets",
                headers=headers,
                json={"name": "knowrix-docs-golden", "questions": items},
            ).json()
            output["dataset_hash"] = dataset["content_hash"]
            for name, body in RUNS.items():
                started = client.post(
                    f"{API}/evaluation/run",
                    headers=headers,
                    json={"dataset_id": dataset["id"], "label": f"gate {name}", **body},
                )
                started.raise_for_status()
                run_id = started.json()["id"]
                run = client.get(f"{API}/evaluation/runs/{run_id}", headers=headers).json()
                if run["status"] != "succeeded":
                    raise RuntimeError(f"run {name} ended {run['status']}: {run['error_message']}")
                per_question: dict[str, dict[str, float]] = {}
                offset = 0
                while True:
                    page = client.get(
                        f"{API}/evaluation/runs/{run_id}/results?limit=100&offset={offset}",
                        headers=headers,
                    ).json()
                    for item in page["items"]:
                        if not item["error_message"]:
                            per_question[item["question_id"]] = item["metrics"]
                    offset += 100
                    if offset >= page["total"]:
                        break
                output["runs"][name] = {
                    "summary": {k: v["mean"] for k, v in run["metrics"]["metrics"].items()},
                    "questions": per_question,
                }
                if name == "rerank":
                    output["config"] = run["config"]["retrieval"]
                print(f"run {name}: {len(per_question)} questions", flush=True)
    return output


def compare(baseline: dict[str, Any], current: dict[str, Any]) -> tuple[bool, list[str]]:
    lines = [
        "| Run | Metric | Baseline | Now | Change (95% interval) | Verdict |",
        "|---|---|---|---|---|---|",
    ]
    failed = False
    if baseline.get("dataset_hash") != current.get("dataset_hash"):
        return True, ["The golden dataset changed: write a new baseline (`--write-baseline`)."]
    for name, metrics in KEY_METRICS.items():
        results = compare_runs(
            baseline["runs"][name]["questions"], current["runs"][name]["questions"]
        )
        for result in results:
            if result.metric not in metrics:
                continue
            regressed = result.verdict == "regressed" and -result.difference >= TOLERANCE
            failed |= regressed
            verdict = "**regressed**" if regressed else result.verdict.replace("_", " ")
            lines.append(
                f"| {name} | {result.metric} | {result.baseline:.3f} | {result.candidate:.3f} "
                f"| {result.difference:+.3f} ({result.ci_low:+.3f} to {result.ci_high:+.3f}) "
                f"| {verdict} |"
            )
    return failed, lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluation regression gate")
    parser.add_argument("folder", type=Path, help="the corpus: docs at the datasets' commit")
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--write-baseline", action="store_true")
    parser.add_argument("--save", type=Path, help="also write this run's results here")
    parser.add_argument("--summary", type=Path, help="append a Markdown report (CI step summary)")
    args = parser.parse_args()
    settings = gate_settings()
    admin = recreate_database(settings)
    try:
        current = measure(args.folder, settings)
    finally:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DATABASE))
        )
        admin.close()
    if args.save:
        args.save.write_text(json.dumps(current, indent=1, sort_keys=True), encoding="utf-8")
    if args.write_baseline:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(
            json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        print(f"baseline written to {args.baseline}")
        return 0
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    failed, lines = compare(baseline, current)
    report = "\n".join(
        [
            "## Evaluation gate",
            "",
            "Failed: a key metric dropped clearly." if failed else "Passed.",
            "",
            *lines,
        ]
    )
    print(report)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as summary:
            summary.write(report + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
