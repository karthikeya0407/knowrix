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

## Backend Phase 4

**No load benchmarks were run.** Single measurements on the development laptop, 2026-12-07,
5 runs each in one process with `time.perf_counter`, data in memory:

| Observation | Value | How |
|---|---|---|
| `check_file` on a 25 MB text file (size, SHA-256, UTF-8 check) | median 60.3 ms (min 58.7, max 64.2) | 26,214,395 bytes of repeated ASCII lines |
| `check_file` on a 25 MB "PDF" (size, SHA-256, first 5 bytes) | median 38.0 ms (min 34.6, max 39.2) | `%PDF-1.7` followed by filler bytes |
| `LocalFileStorage.save` of 25 MB to a temporary folder on C: | median 32.1 ms (min 29.1, max 71.4) | Includes the worker-thread hand-off and the rename |
| Full test suite (100 tests, 41 against PostgreSQL) | 14.22 s (user's run); 12.55 s and 13.02 s (draft runs) | `pytest` summaries |
| Fast tests only (59) | 1.56 s | `pytest -m "not integration"` |

**What this means:** checking and saving the largest allowed file costs well under 0.1 s of
work on this machine, and both run in worker threads, so the event loop stays free. These
numbers do not include receiving the upload over the network, or Starlette writing it to a
temporary file first (uploads over 1 MB are spooled to disk). Most of the longer test time
probably comes from the new integration tests registering and logging in users (two Argon2id
operations each); not measured.

## Backend Phase 5

**No load benchmarks were run.** Single measurements on the development laptop, 2026-12-08:

| Observation | Value | How |
|---|---|---|
| `extract_document` on a dense 100-page PDF | median 7.16 s (runs: 7.16, 6.83, 7.38), about 70 ms per page | 301,899-byte PDF built with `tests/pdf_factory.py` (running header, page numbers, text on every page); result 510 blocks, 170,688 characters; 3 runs in one process, `time.perf_counter`, data in memory |
| Full test suite (166 tests, 59 against PostgreSQL) | 22.24 s (user's run) | `pytest` summary |
| Fast tests only (107) | 1.38 s | `pytest -m "not integration"` |

**What this means:** parsing is the slow part of ingestion, mostly pdfplumber's layout
analysis. At this rate the default limit of 2000 pages would take roughly 2–3 minutes for one
very dense PDF (an extrapolation, not measured). This is why parsing never runs inside the
upload request (TD-055), and why it must move to separate worker processes (KNOWN_ISSUES
KI-027, Phase 15). The 100-page PDF is synthetic; real documents with images, many fonts or
large tables were not measured.

## Backend Phase 6

**No load benchmarks were run.** Single measurements on the development laptop (AMD Ryzen 7
7445HS, Windows 11, Python 3.12.10, one process, `time.perf_counter`, data in memory):

| Observation | Value | How |
|---|---|---|
| Chunking the 21-file documentation corpus (73,631 tokens), per configuration | 0.15–0.31 s for fixed, recursive and sentence; 0.34–0.47 s for semantic (whole corpus, median of 5 runs) | Experiment D part 1, 24 configurations (EXPERIMENT_LOG EXP-D-1), 2026-12-08 |
| The same corpus as **one** document (251,928 bytes of Markdown, 777 blocks), 512 tokens, 64 overlap, metadata-aware | recursive median 116 ms (runs 115, 116, 144, 130, 116); sentence 120 ms; fixed 144 ms; semantic 263 ms. Reading the text first took 67 ms (once) | 5 runs each in one process, 2026-12-20 |
| Full test suite (221 tests, 70 against PostgreSQL) | 21.39 s (user's run) | `pytest` summary |
| Fast tests only (151) | 1.26 s | `pytest -m "not integration"` |
| Chunking unit tests (44) | 0.19 s (user's run) | `pytest tests/test_chunking.py` |

**What this means:** chunking costs about 1.5–4 ms per 1,000 tokens (3.5–6.5 ms for semantic),
tiny next to reading a PDF (about 70 ms per page, Phase 5). It therefore runs inside the
existing ingestion job without a job of its own (TD-067), and the preview can chunk a whole
document during a request (TD-068). Single timings vary by up to about 2× between runs on
this laptop (EXP-D-1), so only large differences are meaningful. The semantic numbers use the
stand-in embedder; a real embedding model (Phase 7) will make semantic chunking much slower,
and will be measured then.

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
- **Uploads:** files are read in 1 MiB pieces for hashing and checking, copied with a 1 MiB
  buffer, and both run in worker threads (`run_in_threadpool`). Oversized requests are refused
  from `Content-Length` before the body is read (TD-044).
- **Document lists** are paged (at most 100 per page) and do not load versions; one document's
  versions are loaded with one extra query (`selectinload`).
- **Ingestion** runs after the upload's response is sent, and parsing runs in a worker thread
  (TD-055). A run's blocks are added in one flush; content is paged (at most 200 blocks per
  page), and the unique (`document_version_id`, `block_index`) constraint gives an index that
  matches the content query's filter and order (query plans not checked yet).
- **Chunking** runs in the same worker thread as parsing, right after it (TD-067). Its
  sentence splitter and `tables_split` metric are linear: the first drafts were quadratic
  and took more than 120 s on a long text, which a test caught. A version's chunks are
  replaced with one `DELETE` and one flush; the unique (`document_version_id`,
  `chunk_index`) constraint gives an index matching the chunk list's filter and order (query
  plans not checked yet). The preview re-reads the stored blocks in one query
  (`all_for_version`) and chunks them in a worker thread.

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
| Embedding time per chunk; semantic chunking with the real embedding model; token counter accuracy | 7 |
| Retrieval latency (dense, sparse, hybrid, reranking) | 8–11 |
| LLM latency, token usage, cost per query | 12 |
| p50 / p95 latency, throughput, error rate, resource usage | 16 |
| Login throughput with hashing moved off the event loop (KI-014) | 16 |
| Upload throughput and latency for large files over HTTP | 16 |
| Ingestion time on real documents (by format and page count) and its effect on other requests | 15–16 |

Method for Phase 16: a load-testing tool against the API running in Docker, with the
machine, data set, concurrency and duration recorded next to every result.
