"""Benchmark with the evaluation backend (Phase 14, EXPERIMENT_LOG EXP-K-1).

Uploads the corpus to a running server with a throwaway account, makes that account an
administrator (with the management command's function: the API has no way to, by design),
stores the golden
dataset through `POST /evaluation/datasets`, starts evaluation runs through `POST
/evaluation/run`, waits for each, compares them with `GET /evaluation/compare`, and prints the
results. The documents and the account are deleted at the end; the dataset, the runs and every
question's result stay in the database.

Run from the backend folder, with the server running (start it with KNOWRIX_LLM_PROVIDER=fake
unless a paid run is intended) and the corpus exported from the commit the datasets name:
    uv run python -m experiments.evaluation_benchmark <folder>/docs \
        evaluation/datasets/knowrix_docs_v1.json evaluation/datasets/knowrix_keywords_v1.json \
        evaluation/datasets/knowrix_unanswerable_v1.json --save results.json
"""

import argparse
import asyncio
import json
import secrets
import time
import uuid
from pathlib import Path
from typing import Any

import psycopg

from app import admin
from app.core.config import Settings
from app.evaluation import golden
from app.retrieval.evaluation import load_dataset
from app.services.documents import ADMIN_ROLE
from experiments.retrieval_evaluation import call

COLUMNS = ("recall@5", "recall@10", "precision@5", "mrr", "ndcg@10")
ANSWER_COLUMNS = (
    "abstention_accuracy",
    "context_precision",
    "context_recall",
    "citation_validity",
    "citation_correctness",
    "citation_coverage",
)
RETRIEVERS = ("dense", "sparse", "hybrid", "rerank")


def database(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.database_host,
        port=settings.database_port,
        user=settings.database_user,
        password=settings.database_password.get_secret_value(),
        dbname=settings.database_name,
        autocommit=True,
    )


def wait(base: str, token, run_id: str) -> dict[str, Any]:
    while True:
        status, run = call(base, "GET", f"/evaluation/runs/{run_id}", token())
        if status != 200:
            raise RuntimeError(f"run lookup failed: {status} {run}")
        if run["status"] in ("succeeded", "failed"):
            return run
        print(f"  {run['questions_done']}/{run['questions']} questions", flush=True)
        time.sleep(5)


def start(base: str, token, body: dict[str, Any]) -> dict[str, Any]:
    status, run = call(base, "POST", "/evaluation/run", token(), body=body)
    if status != 202:
        raise RuntimeError(f"run refused: {status} {run}")
    started = time.perf_counter()
    run = wait(base, token, run["id"])
    run["seconds"] = round(time.perf_counter() - started, 1)
    print(f"{body.get('label')}: {run['status']} in {run['seconds']} s", flush=True)
    return run


def mean(run: dict[str, Any], name: str) -> str:
    value = run["metrics"]["metrics"].get(name)
    return f"{value['mean']:.3f} ({value['questions']})" if value else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluation backend benchmark (EXP-K-1)")
    parser.add_argument("folder", type=Path, help="the exported docs folder (the corpus)")
    parser.add_argument("datasets", type=Path, nargs="+")
    parser.add_argument("--name", default="knowrix-docs-golden")
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    args = parser.parse_args()
    base = args.base_url
    settings = Settings()
    datasets = [load_dataset(path) for path in args.datasets]
    items = golden.merge(datasets)

    email = f"eval-{uuid.uuid4().hex[:8]}@example.com"
    password = secrets.token_urlsafe(24)
    call(base, "POST", "/auth/register", body={"email": email, "password": password})
    asyncio.run(admin._run(settings, email, ADMIN_ROLE), loop_factory=asyncio.SelectorEventLoop)

    def token() -> str:
        body = {"email": email, "password": password}
        return call(base, "POST", "/auth/login", body=body)[1]["access_token"]

    documents: list[str] = []
    output: dict[str, Any] = {"runs": {}, "comparisons": {}}
    try:
        access = token()
        files = sorted(args.folder.rglob("*.md"))
        started = time.perf_counter()
        for path in files:
            status, doc = call(
                base, "POST", "/documents/upload", access, upload=(path.name, path.read_bytes())
            )
            if status != 201:
                raise RuntimeError(f"upload failed: {status} {doc}")
            documents.append(doc["id"])
        while True:
            states = [
                call(base, "GET", f"/documents/{d}/status", access)[1]["status"] for d in documents
            ]
            if all(state in ("ready", "failed") for state in states):
                break
            time.sleep(1)
        print(f"{len(documents)} documents processed in {time.perf_counter() - started:.1f} s")

        status, dataset = call(
            base,
            "POST",
            "/evaluation/datasets",
            token(),
            body={
                "name": args.name,
                "description": "The three question sets of Phases 8, 9 and 13, merged "
                "(tags set:<name> say which).",
                "questions": items,
            },
        )
        if status not in (200, 201):
            raise RuntimeError(f"dataset refused: {status} {dataset}")
        print(f"dataset {dataset['name']} v{dataset['version']}: {dataset['questions']} questions")
        output["dataset"] = dataset

        runs = output["runs"]
        for retriever in RETRIEVERS:
            runs[retriever] = start(
                base,
                token,
                {
                    "dataset_id": dataset["id"],
                    "mode": "retrieval",
                    "retriever": retriever,
                    "label": f"EXP-K-1 retrieval {retriever}",
                },
            )
        runs["answers"] = start(
            base,
            token,
            {"dataset_id": dataset["id"], "mode": "answers", "label": "EXP-K-1 answers"},
        )
        runs["answers-no-abstention"] = start(
            base,
            token,
            {
                "dataset_id": dataset["id"],
                "mode": "answers",
                "label": "EXP-K-1 answers, abstention off",
                "settings": {"abstention_enabled": False},
            },
        )
        for a, b in (
            ("dense", "sparse"),
            ("hybrid", "rerank"),
            ("answers-no-abstention", "answers"),
        ):
            status, comparison = call(
                base,
                "GET",
                f"/evaluation/compare?baseline={runs[a]['id']}&candidate={runs[b]['id']}",
                token(),
            )
            if status != 200:
                raise RuntimeError(f"comparison failed: {status} {comparison}")
            output["comparisons"][f"{a} -> {b}"] = comparison
    finally:
        access = token()
        deleted = sum(call(base, "DELETE", f"/documents/{d}", access)[0] == 204 for d in documents)
        print(f"deleted {deleted} of {len(documents)} documents")
        with database(settings) as connection:
            connection.execute("DELETE FROM users WHERE email = %s", (email,))
        args.save.write_text(json.dumps(output, indent=1), encoding="utf-8")

    runs = output["runs"]
    print("\n| Retriever | " + " | ".join(COLUMNS) + " | p50 / p95 ms | Run s |")
    print("|---" * (len(COLUMNS) + 3) + "|")
    for retriever in RETRIEVERS:
        run = runs[retriever]
        latency = run["metrics"].get("latency_ms", {})
        print(
            f"| {retriever} | "
            + " | ".join(mean(run, name) for name in COLUMNS)
            + f" | {latency.get('p50')} / {latency.get('p95')} | {run['seconds']} |"
        )
    print("\n| Answer run | simulated | " + " | ".join(ANSWER_COLUMNS) + " | withheld |")
    print("|---" * (len(ANSWER_COLUMNS) + 3) + "|")
    for name in ("answers", "answers-no-abstention"):
        run = runs[name]
        a = run["metrics"]["abstention"]
        withheld = (
            f"unanswerable {a['unanswerable_withheld']}/{a['unanswerable']}, "
            f"answerable {a['answerable_withheld']}/{a['answerable']}"
        )
        print(
            f"| {name} | {run['simulated']} | "
            + " | ".join(mean(run, n) for n in ANSWER_COLUMNS)
            + f" | {withheld} |"
        )
    print("\nRetrieval by question set (rerank):")
    for tag, group in runs["rerank"]["metrics"]["by_tag"].items():
        if tag.startswith("set:"):
            metrics = group["metrics"]
            print(
                f"- {tag} ({group['questions']}): recall@5 "
                f"{metrics.get('recall@5', {}).get('mean', '-')}, mrr "
                f"{metrics.get('mrr', {}).get('mean', '-')}"
            )
    for label, comparison in output["comparisons"].items():
        print(f"\n{label}: changed {comparison['changed_settings']}")
        for metric in comparison["metrics"]:
            print(
                f"- {metric['metric']}: {metric['baseline']:.3f} -> {metric['candidate']:.3f} "
                f"({metric['difference']:+.3f}, 95% CI {metric['ci_low']:+.3f} to "
                f"{metric['ci_high']:+.3f}; {metric['better']} better, {metric['worse']} worse) "
                f"{metric['verdict']}"
            )
        for warning in comparison["warnings"]:
            print(f"  warning: {warning}")


if __name__ == "__main__":
    main()
