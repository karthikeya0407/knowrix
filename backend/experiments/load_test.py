# The workers of one pass finish inside that pass, so binding its lists late is intended.
# ruff: noqa: B023
"""Load test (Phase 16, EXPERIMENT_LOG EXP-L-1): latency, throughput, error rate, resource
usage, tokens and cost per query, against a running server.

Uploads the corpus with a throwaway account (deleted afterwards, with its documents), waits
until every document is ready, then sends the evaluation questions to each scenario at several
concurrency levels. Each scenario runs the questions twice: the first pass is "cold" (new
questions), the second "warm" (the same questions again: what a cache can help). The server's
CPU time and memory are read from Windows for the process given by --server-pid.

Run from the backend folder, with the server running (KNOWRIX_TASK_BACKEND=inline so no worker
is needed, KNOWRIX_LLM_PROVIDER=fake for answers without cost, and rate limits raised so the
test is not refused):
    uv run python -m experiments.load_test <folder>/docs --server-pid <pid> --save out.json
"""

import argparse
import asyncio
import json
import secrets
import statistics
import subprocess
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2

from app.core.config import Settings
from app.generation.cost import answer_cost
from app.generation.providers import Usage
from app.retrieval.evaluation import load_dataset

DATASETS = (
    "evaluation/datasets/knowrix_docs_v1.json",
    "evaluation/datasets/knowrix_keywords_v1.json",
)
SCENARIOS = {
    "dense": ("POST", "/search", lambda q: {"query": q, "retriever": "dense", "top_k": 10}),
    "sparse": ("POST", "/search", lambda q: {"query": q, "retriever": "sparse", "top_k": 10}),
    "hybrid": ("POST", "/search/hybrid", lambda q: {"query": q, "top_k": 10}),
    "retrieve": ("POST", "/search/retrieve", lambda q: {"query": q, "top_k": 10}),
    "chat": ("POST", "/chat", lambda q: {"question": q}),
    "documents": ("GET", "/documents?limit=50", None),
}
PRICE_MODEL = "claude-opus-5-5"


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, round(share * len(ordered) + 0.5) - 1))]


def process_usage(pid: int | None) -> dict[str, float] | None:
    """CPU seconds and working set (MB) of a Windows process."""
    if not pid:
        return None
    command = (
        f"$p = Get-Process -Id {pid}; "
        "'{0} {1}' -f $p.TotalProcessorTime.TotalSeconds, ($p.WorkingSet64 / 1MB)"
    )
    output = subprocess.run(  # noqa: S603
        ["powershell", "-NoProfile", "-Command", command],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return {"cpu_s": float(output[0]), "memory_mb": float(output[1])}


async def scenario(
    client: httpx2.AsyncClient, name: str, questions: list[str], concurrency: int, headers: dict
) -> dict[str, Any]:
    method, path, body = SCENARIOS[name]
    result: dict[str, Any] = {"scenario": name, "concurrency": concurrency, "passes": {}}
    for pass_name in ("cold", "warm"):
        latencies: list[float] = []
        server: list[float] = []
        errors: dict[str, int] = {}
        cached = 0
        tokens = {"input": 0, "output": 0}
        cost = Decimal("0")
        queue = list(questions)

        async def worker() -> None:
            nonlocal cached, cost
            while queue:
                question = queue.pop()
                started = time.perf_counter()
                try:
                    response = await client.request(
                        method, path, headers=headers, json=body(question) if body else None
                    )
                except httpx2.HTTPError as exc:
                    errors[type(exc).__name__] = errors.get(type(exc).__name__, 0) + 1
                    continue
                latencies.append((time.perf_counter() - started) * 1000)
                if response.status_code >= 400:
                    key = str(response.status_code)
                    errors[key] = errors.get(key, 0) + 1
                    continue
                data = response.json()
                if isinstance(data, dict):
                    timings = data.get("timings_ms") or {}
                    if "total" in timings:
                        server.append(timings["total"])
                    if data.get("cached") or data.get("answer_cached"):
                        cached += 1
                    usage = data.get("usage")
                    if usage:
                        tokens["input"] += usage["input_tokens"]
                        tokens["output"] += usage["output_tokens"]
                        priced = answer_cost(
                            PRICE_MODEL,
                            Usage(usage["input_tokens"], usage["output_tokens"]),
                            Settings(_env_file=None).llm_prices,
                        )
                        cost += priced or 0

        began = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(concurrency)))
        wall = time.perf_counter() - began
        done = len(latencies)
        answered = done
        result["passes"][pass_name] = {
            "requests": len(questions),
            "errors": errors,
            "error_rate": round(sum(errors.values()) / len(questions), 4),
            "p50_ms": round(percentile(latencies, 0.5), 1) if latencies else None,
            "p95_ms": round(percentile(latencies, 0.95), 1) if latencies else None,
            "mean_ms": round(statistics.fmean(latencies), 1) if latencies else None,
            "server_p50_ms": round(percentile(server, 0.5), 1) if server else None,
            "throughput_rps": round(done / wall, 2),
            "wall_s": round(wall, 1),
            "cached": cached,
            "tokens_per_query": {k: round(v / max(answered, 1)) for k, v in tokens.items()}
            if tokens["input"]
            else None,
            "est_cost_per_query_usd": float(round(cost / max(answered, 1), 6))
            if tokens["input"]
            else None,
        }
        measured = result["passes"][pass_name]
        print(
            f"{name:9} c={concurrency} {pass_name}: p50 {measured['p50_ms']} ms, "
            f"p95 {measured['p95_ms']} ms, {measured['throughput_rps']} req/s, "
            f"errors {errors or 0}, cached {cached}",
            flush=True,
        )
    return result


async def run(args: argparse.Namespace) -> dict[str, Any]:
    base = args.base_url
    questions = [q.question for path in DATASETS for q in load_dataset(Path(path)).questions]
    if args.questions:
        questions = questions[: args.questions]
    email = f"eval-{uuid.uuid4().hex[:8]}@example.com"
    password = secrets.token_urlsafe(24)
    output: dict[str, Any] = {"results": [], "questions": len(questions)}
    async with httpx2.AsyncClient(base_url=base, timeout=300) as client:
        await client.post("/auth/register", json={"email": email, "password": password})

        async def login() -> dict[str, str]:
            response = await client.post("/auth/login", json={"email": email, "password": password})
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        headers = await login()
        documents = []
        try:
            for path in sorted(args.folder.rglob("*.md")):
                response = await client.post(
                    "/documents/upload",
                    headers=headers,
                    files={"file": (path.name, path.read_bytes())},
                )
                response.raise_for_status()
                documents.append(response.json()["id"])
            while True:
                states = [
                    (await client.get(f"/documents/{d}/status", headers=headers)).json()["status"]
                    for d in documents
                ]
                if all(s in ("ready", "failed") for s in states):
                    break
                await asyncio.sleep(1)
            print(f"{len(documents)} documents ready", flush=True)
            for name in args.scenarios:
                for concurrency in args.concurrency:
                    headers = await login()  # tokens last 15 minutes
                    if args.flush_cache:
                        flush_cache()
                    before = process_usage(args.server_pid)
                    result = await scenario(client, name, questions, concurrency, headers)
                    after = process_usage(args.server_pid)
                    if before and after:
                        result["server"] = {
                            "cpu_s": round(after["cpu_s"] - before["cpu_s"], 1),
                            "memory_mb": round(after["memory_mb"]),
                        }
                    output["results"].append(result)
        finally:
            headers = await login()
            for d in documents:
                await client.delete(f"/documents/{d}", headers=headers)
            print(f"deleted {len(documents)} documents", flush=True)
    return output


def flush_cache() -> None:
    """Delete every cached entry (`knowrix:cache:*`), so the next pass starts cold."""
    import redis

    client = redis.Redis.from_url(Settings().redis_url())
    keys = list(client.scan_iter("knowrix:cache:*", count=1000))
    if keys:
        client.delete(*keys)
    client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load test (EXP-L-1)")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    parser.add_argument("--concurrency", nargs="+", type=int, default=[1, 4])
    parser.add_argument("--questions", type=int, default=0, help="use only the first N questions")
    parser.add_argument("--server-pid", type=int)
    parser.add_argument(
        "--flush-cache", action="store_true", help="empty the cache before each scenario"
    )
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    args = parser.parse_args()
    output = asyncio.run(run(args), loop_factory=asyncio.SelectorEventLoop)
    args.save.write_text(json.dumps(output, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
