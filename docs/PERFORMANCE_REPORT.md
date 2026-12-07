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

## Backend Phase 2

**No performance benchmarks were run.** The schema has no data and no queries that matter for
RAG performance yet; vector and full-text indexes arrive in Phases 7 and 9.

Observed incidentally (not benchmarks; single runs on a development laptop, database in Docker
Desktop on WSL 2):

| Observation | Value | How |
|---|---|---|
| `/health/ready` with PostgreSQL, first request | 126.87 ms (`duration_ms`) | Live server, 2026-12-05; includes opening the first pooled connection |
| `/health/ready`, following requests | about 6–8 ms | Same session; the pooled connection is reused |
| `/health/ready` with the database stopped | 503 after ~1995 ms | The 2-second readiness timeout cut the connection attempt off |
| `/health/ready`, server without `--reload` on the selector loop, first request | 54.04 ms | 2026-12-06, one request |
| Full test suite (26 tests, 8 against PostgreSQL) | 2.39 s and 2.16 s | `pytest` summaries, 2026-12-06 and 2026-12-07; includes creating and migrating `knowrix_test` |
| Fast tests only (18) | 0.67 s | `pytest -m "not integration"`, 2026-12-07 |

## Backend Phase 3

**No load benchmarks were run.** Single measurements on the development laptop:

| Observation | Value | How |
|---|---|---|
| Argon2id hash of one password (64 MiB, 3 passes, 4 lanes) | median 80.8 ms (min 79.0, max 111.9) | 7 calls to `hash_password` in one process, `time.perf_counter`, 2026-12-07 |
| Argon2id check of one password | median 80.9 ms (min 75.9, max 91.5) | 7 calls to `verify_password`, same run |
| Full test suite (54 tests, 24 against PostgreSQL) | 5.46 s | `pytest` summary, 2026-12-07 (was 2.2 s with 27 tests; most of the increase is password hashing in the auth tests) |
| Fast tests only (30) | 1.09 s | `pytest -m "not integration"`, 2026-12-07 |

**What this means:** each register and login spends about 80 ms of CPU on purpose; that
cost is what makes stolen password hashes slow to crack. It currently runs on the event loop,
so it delays every other request while it runs (KNOWN_ISSUES KI-014). The share of the test
time spent on hashing is an estimate, not measured.

Every authenticated request also makes one primary-key lookup of the user and role
(TD-039). Not measured separately.

## Design choices that affect performance

- **Connection pool:** 5 connections plus up to 10 overflow, 30 s wait, `pool_pre_ping`
  (one cheap check per checkout, so a restarted database does not cause errors). Configurable
  with `KNOWRIX_DATABASE_POOL_SIZE`, `..._MAX_OVERFLOW`, `..._POOL_TIMEOUT`.
- **UUID v7 keys** are time-ordered, so inserts append to the primary-key index instead of
  scattering like random UUIDs (TD-027).
- **Every foreign key is indexed**, so joins and cascading deletes do not scan whole tables.
- **`lazy="raise"`** makes accidental N+1 query patterns fail loudly instead of running slowly.
- **SQLAlchemy 2.0 runs without its compiled extensions** on this machine (KI-010). Not
  measured; revisit in the Linux containers.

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
| Vector index build time and query latency (HNSW vs IVFFlat) | 7 |
| Retrieval latency (dense, sparse, hybrid, reranking) | 8–11 |
| LLM latency, token usage, cost per query | 12 |
| p50 / p95 latency, throughput, error rate, resource usage | 16 |
| Login throughput with hashing moved off the event loop (KI-014) | 16 |

Method for Phase 16: a load-testing tool against the API running in Docker, with the
machine, data set, concurrency and duration recorded next to every result.
