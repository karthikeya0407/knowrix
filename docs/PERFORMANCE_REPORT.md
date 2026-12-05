# Performance Report

_Only measured results are recorded here. A number without a measurement method is not a result._

## Backend Phase 1

**No performance benchmarks were run.** Phase 1 has only health endpoints, and measuring them
would not say anything useful about the RAG system.

Observed incidentally (not benchmarks; single runs on a development laptop):

| Observation | Value | How |
|---|---|---|
| Full test suite (15 tests) | 0.32 s | `pytest` summary, 2026-12-05 |
| Readiness check timeout | 2.0 s per check | Configured (`CHECK_TIMEOUT_SECONDS`); a hanging check was cut off after 2009 ms in a manual test |

## Design choices that affect performance

- Readiness checks run concurrently (`asyncio.gather`), so total time is the slowest check,
  not the sum.
- Liveness never touches a dependency, so it stays fast under database problems.
- `get_settings()` is cached; `.env` is read once per process.
- The request middleware is plain ASGI and does not buffer response bodies (TD-018).
- `uvicorn[standard]` adds the faster `httptools` HTTP parser (verified importable on this
  machine). Its `uvloop` event loop is not installed on Windows; it will apply in the Linux
  containers.

## Planned measurements

| Metric | Phase |
|---|---|
| Retrieval latency (dense, sparse, hybrid, reranking) | 8–11 |
| LLM latency, token usage, cost per query | 12 |
| p50 / p95 latency, throughput, error rate, resource usage | 16 |

Method for Phase 16: a load-testing tool against the API running in Docker, with the
machine, data set, concurrency and duration recorded next to every result.
