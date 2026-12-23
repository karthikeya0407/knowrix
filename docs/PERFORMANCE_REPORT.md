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
stand-in embedder; a real embedding model (Phase 7) makes semantic chunking much slower: it
embeds every sentence (measured with search quality in Phase 8).

## Backend Phase 7

**No load benchmarks were run.** Single measurements on the development laptop (AMD Ryzen 7
7445HS, 6 cores / 12 threads, Windows 11, Python 3.12.10, onnxruntime 1.32.0, PostgreSQL 18.7
with pgvector 0.8.7 in Docker):

| Observation | Value | How |
|---|---|---|
| Embedding 399 chunks (mean 230 tokens) with bge-small | 20.6 s best of 3 (19.4 chunks/s); 27–29 s (13.8–14.7 chunks/s) in four later runs the same day | EXPERIMENT_LOG EXP-E-1 |
| The same with all-MiniLM-L6-v2 / snowflake-arctic-embed-s / bge-base | 59.5 / 21.1 / 6.4 chunks/s | EXP-E-1 |
| Loading a downloaded model | 0.12–0.48 s | EXP-E-1 |
| ONNX Runtime threads: 6 against the default | no difference (14.2, 14.1 against 14.7, 13.8 chunks/s) | EXP-E-1, alternating rounds |
| Upload to `ready` for `docs/ARCHITECTURE.md` (7 chunks) on the live server, first document after start (model loaded during the run) | 2.2 s | Phase 7 live check |
| Vector index build, 20,000 × 384 dimensions | HNSW (`m` 16, `ef_construction` 64): 4.3–5.2 s, 39 MB. IVFFlat (141 lists): 0.8–1.3 s, 32 MB. Table: 31 MB | `backend/experiments/vector_index_benchmark.sql`, `\timing` |
| Search for the 10 nearest, 20,000 vectors in overlapping clusters, 50 queries (clean run) | exact: p50 7.88 ms, p95 9.55 ms. HNSW `ef_search` 40: 0.62 / 0.86 ms, recall@10 1.000; `ef_search` 100: 1.53 / 1.89 ms, 1.000. IVFFlat 1 probe: 0.09 / 0.13 ms, 0.846–0.918; 10 probes: 0.55 / 0.77 ms, 0.970–0.976 | below |
| The same on uniformly random vectors (worst case: no structure at all) | HNSW `ef_search` 40: recall@10 0.228, 100: 0.408; IVFFlat 10 probes: 0.188; exact 9.3 ms p50 | below (ran while an embedding test used the CPU) |
| Full test suite (249 tests, 81 against PostgreSQL) | 27.62 s | `pytest` summary |
| Fast tests only (168) | 3.49 s | `pytest -m "not integration"` |

**Vector benchmark method:** `backend/experiments/vector_index_benchmark.sql`, run with `psql` in the scratch database
(`knowrix_scratch`): 20,000 vectors of 384 dimensions built from 1,000 random topic centres
plus noise as large as the centres' spread (so neighbours cross clusters, as real embeddings
do), 50 query vectors drawn the same way, exact top 10 as the reference, each query timed
inside PostgreSQL with `clock_timestamp()` (no network or Python time included). A first run
with tighter clusters (200 centres, a quarter of the noise) was too easy (IVFFlat found
everything with 1 probe) and is not used. IVFFlat's recall changes between runs because its
lists are learned from a random sample. The tables were dropped afterwards.

**What this means:** embedding, not search, is the slow part of Phase 7: about 50–70 ms per
chunk on this CPU, so a 500-chunk document needs roughly half a minute of CPU in the
background job (KNOWN_ISSUES KI-042). Search through HNSW takes under a millisecond inside the
database at 20,000 vectors, about 10× faster than exact search, without losing results on
clustered data. Random vectors show HNSW's limits (no structure to follow); real embeddings
are clustered, and Phase 8 measures recall on the real corpus. Single timings vary by about
30% between runs on this laptop.

## Backend Phase 8

**No load benchmarks were run.** Single measurements on the same laptop:

| Observation | Value | How |
|---|---|---|
| `POST /search` on the live server, 135 searches (45 questions × 3), 451 chunks of 23 documents, bge-small, `top_k` 10 | server total p50 **23.65 ms**, p95 32.92 ms: question embedding 8.74 / 14.42 ms, database search 14.72 / 18.72 ms; client round trip 50.2 / 62.9 ms | EXPERIMENT_LOG EXP-E-2, `retrieval_evaluation.py service` |
| Search quality of that service against exact search | identical (recall@10 0.804, MRR 0.622, NDCG@10 0.614) | EXP-E-2 |
| 23 documents uploaded and processed (451 chunks embedded) | 39.8 s from the first upload to all ready | EXP-E-2 |
| Same corpus, chunk and embed in one process: bge-small / arctic-embed-s / bge-base / MiniLM | 33.0 / 29.0 / 93.1 / 10.1 s | EXP-E-2 |
| Question embedding plus exact search over 451 chunks (in memory) | 8.0 ms p50 (bge-small), 24.1 (bge-base), 4.0 (MiniLM) | EXP-E-2 |
| Semantic chunking of the corpus (embeds every sentence) | 142.4 s against 32.1 s for recursive | EXP-D-2 |
| Single search in the live check (2 chunks, first search after start) | 28.8 ms (embedding 18.03, search 10.77) | Phase 8 live check |
| Full test suite (279 tests) | 37.29 s | `pytest` summary |

**What this means:** a search costs about 25 ms on the server, a third of it embedding the
question; the rest is the database query (filters, joins to documents and versions, HNSW).
The client round trip doubles that because the evaluation script opens a new connection for
each request and every request checks the access token against the database. `hnsw.ef_search`
was not tuned: at 451 vectors the results already equal exact search; it matters at tens of
thousands of vectors (Phase 7 benchmark: `ef_search` 40 already gave recall@10 1.000 at
20,000 clustered vectors).

## Backend Phase 9

**No load benchmarks were run.** Single measurements on the same laptop:

| Observation | Value | How |
|---|---|---|
| `POST /search` sparse, live server, 451 chunks, 70 questions × 3 | server p50 16.09 / p95 20.76 ms (paraphrased), 13.73 / 18.90 ms (keywords); a single live-check search 16.48 ms (analysis 2.57, search 13.91) | EXPERIMENT_LOG EXP-A-2 |
| `POST /search` dense, same run | 18.30 / 23.55 ms and 17.96 / 20.17 ms | EXP-A-2 |
| BM25 query alone (scratch database, copies of the corpus, 70 questions) | **451 chunks: p50 9.8 ms**, p95 13.0; **4,510: 95.6 ms**, p95 134.1; **22,550: 435.0 ms**, p95 653.3 | below |
| Same before keeping only the question's words with `setweight` + `ts_filter` | 13.3 / 122.9 / 612.4 ms p50 at the same sizes | below |
| First BM25 draft, statistics step inlined by PostgreSQL | 150–1500 ms at 451 chunks; 7–12 ms with `MATERIALIZED` | EXP-A-1 |
| Adding `search_vector` to existing chunks | part of the migration (the development database had no chunks at the time) | migration `1e74b5a864ca` |
| Full test suite (295 tests) | 41.63 s | `pytest` summary |

**Scaling method:** the 451 chunks of the docs corpus copied 1, 10 and 50 times into a
temporary table in `knowrix_scratch` with the production word function and a GIN index,
`ANALYZE`d, then the 70 questions ranked by the same BM25 SQL, timed from Python (one round
trip each). At 22,550 chunks the plan showed why: a typical natural question ("…refresh
token…already used…") matched 12,650 chunks (56%) through common words, and every matched
chunk's word list is read. The GIN index finds matches but cannot skip that work.

**What this means:** at the sizes this project has today, keyword search is as fast as
dense search (under 20 ms). It grows linearly with the chunks one user can search: about
0.1 s at 5,000 chunks and 0.4 s at 22,000. KNOWN_ISSUES KI-048 records the options (a real
inverted index in the project's own database image, or pruning very common words).

## Backend Phase 10

**No load benchmarks were run.** Single measurements on the same laptop, live server, 451
chunks, 70 questions × 3:

| Observation | Value | How |
|---|---|---|
| `POST /search/hybrid` (RRF 60, 20 each) | server p50 32.81 / p95 45.02 ms (paraphrased), 31.50 / 42.73 ms (keywords); earlier run 26.78 / 31.96 and 26.27 / 30.34 ms | EXPERIMENT_LOG EXP-B-1 |
| Inside hybrid (server log, 210 searches, p50) | dense 29.84 ms and sparse 28.30 ms concurrently; retrieval step 31.88 ms; **fusion 0.39 ms**; total 32.30 ms | EXP-B-1 |
| Same run, alone | dense 20.18 ms (embedding 9.50 + search 10.61), sparse 17.59 ms (analysis 1.88 + search 15.68): one after the other ≈ 37.8 ms | EXP-B-1 |
| Live check, first hybrid search after start | 39.91 ms (dense 38.08, sparse 35.37, fusion 0.13) | Phase 10 live check |
| Full test suite (309 tests) | 57.24 s (a server was running at the same time) | `pytest` summary |

**What this means:** hybrid search costs about the slower retriever plus the slowdown of
running both together (they share one event loop, the CPU and the database): 26–33 ms here,
5–6 ms less than running them one after the other. Fusion is negligible. On large corpora
keyword search's growth (KI-048) will dominate hybrid latency.

## Backend Phase 11

**No load benchmarks were run.** Single measurements on the same laptop:

| Observation | Value | How |
|---|---|---|
| `POST /search/retrieve` (hybrid + int8 MiniLM-L-6, 10 candidates), live server, 70 questions × 3 | server p50 **389.22** / p95 460.97 ms (paraphrased), 367.94 / 452.12 ms (keywords); hybrid alone in the same run 31.45 / 35.72 and 34.21 / 60.92 ms | EXPERIMENT_LOG EXP-C-1 |
| Reranking 10 / 20 candidates per question (24 questions, p50) | int8 MiniLM-L-6: 378 / 673 ms; MiniLM-L-6: 640 / 1129; int8 MiniLM-L-12: 760 / 1307; MiniLM-L-12: 1241 / 2223; jina tiny: 550 / 960; jina turbo: 810 / 1417; bge-reranker-base: 3951 / 7006 ms | EXP-C-1 / EXP-H-1 |
| One cross-encoder pass, 10 identical ~300-token texts (5 runs, median) | MiniLM-L-6: 405 ms (all threads), 1114 ms (1 thread); int8: 218 ms; int8 MiniLM-L-12: 428 ms. Limiting input to 256 tokens: 5–10% faster (chunks are mostly shorter); batch size: no effect | quick benchmark while choosing |
| Live check, 2 candidates | rerank 13.89 ms, total 44.92 ms | Phase 11 live check |
| First load of the reranker (downloaded) | 0.2–0.3 s; first download 17–31 s for the small models, 245 s for bge-reranker-base (1 GB) | EXP-C-1 |
| Full test suite (322 tests) | 56.72 s | `pytest` summary |

**What this means:** on this CPU a cross-encoder pass costs about 35 ms per candidate, so
reranking dominates the retrieval step (0.37 of 0.39 s). That is why only
`POST /search/retrieve` reranks, with 10 candidates, and why the int8 file was chosen. On a
faster server CPU the same budget may allow MiniLM-L-12 (KNOWN_ISSUES KI-054).

## Backend Phase 12

**Answer latency, tokens and cost with the real model are not measured yet** (no API key,
KNOWN_ISSUES KI-057). Measured with the stand-in model on the live server:

| Observation | Value | How |
|---|---|---|
| Retrieval for an answer (hybrid + reranking of 10 candidates, first question after start) | 223.57 ms | Phase 12 live check |
| Generation with the stand-in | 0.25 ms (no model) | live check |
| Full test suite (342 tests) | 59.66 s | `pytest` summary |

**What to expect:** retrieval costs about 0.2–0.4 s (TD-082); Claude's answer will dominate
(seconds), which is why answers stream. Context is capped at 3,000 approximate tokens and the
model is not called when nothing was retrieved. Experiment I measures the budget's effect on
quality, tokens, cost and latency once a key exists.

## Backend Phase 13

| Observation | Value | How |
|---|---|---|
| Evidence check | 1.1 ms p50, 1.6 ms p95 | in process, on the contexts of 100 questions |
| Conflict check | 3.5 ms p50, 5.1 ms p95 | the same contexts |
| A withheld answer, start to finish | 55–58 ms (two tiny documents) | live check; no model call, cost 0 |
| Test suite (373 tests) | 51 s in three groups side by side | wall clock |

Not timed on their own: the upload-date query (one per answer) and the look-up of unknown
words (one small query per missing word, only when the evidence is weak). Both are part of the
answer's `retrieval` time. Each question stopped before generation saves a paid call.

## Backend Phase 14

From the evaluation runs of EXP-K-1 (100 questions, the server on the development laptop,
one question at a time in retrieval runs):

| Observation | Value | How |
|---|---|---|
| Dense / sparse / hybrid retrieval | p50 23 / 21 / 32 ms, p95 30 / 30 / 40 ms | per question, server timings |
| Hybrid + reranking (10 candidates) | p50 481 ms, p95 647 ms | the same; slower than EXP-H-1 (about 400 ms) while the run competes with its own polling |
| A retrieval run, 100 questions | 5.3 s (53 s reranked) | queued to finished |
| An answer run, 100 questions (stand-in model) | 42 s; 48 s with abstention off | the same |
| Starting a run (reading 23 documents' text, locating 140 quotes) | under 1 s | the request |
| A comparison (13 metrics, 5,000 bootstrap draws each) | well under 1 s | the request |
| Test suite (405 tests) | 53 s in three groups side by side | wall clock |

A judged answer run costs one model call per answered question on top of the answer itself;
not measured until the API key exists (KNOWN_ISSUES KI-066).

## Backend Phase 15

From the live check with a real worker (`threads` pool, 2 jobs at once) on the development
laptop:

| Observation | Value | How |
|---|---|---|
| Upload request (the API only saves and sends) | 225–265 ms | client time |
| Upload to `ready`, first document of a worker | 4.5 s | most of it loading the embedding model |
| Reading and chunking `API_DOCUMENTATION.md` (ingestion job) | 0.1 s | job timestamps |
| Worker killed mid-job to `ready` | 82 s | 30 s lease, 10 s sweep, worker start, a 617 KB document embedded again |
| Redis stopped to `ready` after it is back | 12 s | sweep interval 10 s, resend after 20 s |
| Upload while Redis is down | 2.8 s (was 8.8 s) | the send gives up after one quick retry |
| Test suite (425 tests) | 53 s in three groups side by side | wall clock |

The API process no longer parses or embeds documents; the embedding model is loaded there only
for search and answers.

## Backend Phase 16

EXP-L-1 (70 questions, two passes, 1 and 4 clients; details in EXPERIMENT_LOG):

| Request | Uncached p50 / p95 | Cached p50 / p95 | Throughput uncached → cached |
|---|---|---|---|
| Reranked search, 1 client | 469 / 550 ms | 19 / 22 ms | 2.2 → 50.8 req/s |
| Reranked search, 4 clients | 1,612 / 1,893 ms | 37 / 50 ms | 2.5 → 105.8 req/s |
| Answer (stand-in model), 1 client | 506 / 581 ms | 62 / 73 ms | 2.0 → 15.0 req/s |
| Hybrid search, 4 clients | 146 / 241 ms | 31 / 37 ms | 25 → 125 req/s |
| Document list, 4 clients | 32 / 60 ms | (not cached) | 108–119 req/s |

| Other observation | Value |
|---|---|
| Error rate | 0 in every measured run |
| Server memory | 1.4–1.9 GB (embedding model, reranker, four concurrent rerankings) |
| CPU per uncached reranked search | about 3 s of CPU time across cores |
| Tokens and estimated cost per answer | 1,591 input and 55 output tokens, about $0.0075 at Opus 5.5 prices (stand-in token counts); $0 when cached |
| A Redis round trip | 1.1 ms p50 (through Docker Desktop's network) |
| What a cache miss adds | 5–10 ms on fast searches; not measurable on reranked search |
| Database queries of a search | 2–7 ms (24 documents) |
| 16 logins at once | 1.6 s; health check 7.8 ms p50 meanwhile |
| Test suite (443 tests) | about 62 s in three groups side by side |

## Backend Phase 17

The same load test (70 questions, one client, cache emptied first), with traces and metrics
exported to the local stack and without exporting (the instrumentation itself runs in both):

| Request | p50 / p95, exporting | p50 / p95, not exporting |
|---|---|---|
| Dense search | 48.9 / 54.0 ms | 46.6 / 55.7 ms |
| Hybrid search | 65.1 / 98.0 ms | 58.4 / 76.2 ms |
| Reranked search | 509 / 614 ms | 472 / 546 ms |
| Answer (stand-in model) | 520 / 570 ms | 513 / 594 ms |

Exporting adds about 2–7 ms on the fast searches; the reranked-search difference is within the
run-to-run spread seen in Phase 16 (about ±10%). Compared with Phase 16's numbers, creating
spans and metrics adds roughly 4–7 ms per request on fast searches (KI-082). Errors: 0. The
observability containers use about 0.4 GB of memory; they run only with the `observability`
profile.

## Design choices that affect performance

- **Connection pool:** 5 connections plus up to 10 overflow, 30 s wait, `pool_pre_ping`
  (one cheap check per checkout, so a restarted database does not cause errors). Configurable
  with `KNOWRIX_DATABASE_POOL_SIZE`, `..._MAX_OVERFLOW`, `..._POOL_TIMEOUT`. A request's
  session returns its connection before background work starts (TD-078), so a burst of
  uploads no longer holds one connection per processing run.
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
- **Embedding** (Phase 7) runs in the same worker thread right after chunking, in batches of
  32 (`KNOWRIX_EMBEDDING_BATCH_SIZE`). The model is loaded once per process, on first use,
  behind a lock. Vectors are inserted with one multi-row `INSERT`. Searches use the per-model
  HNSW index (TD-071) with `hnsw.iterative_scan = strict_order`, so filters (owner, document,
  type) keep scanning the index instead of returning too few results.
- **Search** (Phase 8) embeds the question in a worker thread and runs one SQL query (HNSW
  order, owner and metadata filters, joins for the document's title, type and version).
  `top_k` is capped at 50 and the question at 1000 characters.
- **Keyword search** (Phase 9) uses two queries: one turns the question into words with the
  same SQL function as the chunks, one ranks with BM25. The searchable words are stored
  (generated column), so nothing is parsed at search time except the question; a GIN index
  finds the matching chunks; each step is `MATERIALIZED` so PostgreSQL computes it once.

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
| `hnsw.ef_search` against recall on a larger real corpus | 20 |
| Reranking latency on the production hardware (KI-054) | 20 |
| Answer latency (time to first word, total), tokens and cost per answer; context budgets (Experiment I) | 12 (waiting for the API key) |
| Keyword search on a large corpus after KI-048 is addressed | 19 |
| Upload throughput and latency for large files over HTTP | 20 |
| Ingestion time on real documents (by format and page count) in the worker | 20 |

Measured in Phase 16 (EXP-L-1): p50 / p95 latency, throughput, error rate, CPU and memory,
tokens and cost per query, hybrid search under concurrent load (no pool waits or errors with
four clients), logins with hashing off the event loop. Method: `experiments/load_test.py`
against the server on the development laptop, with the data set, concurrency and passes
recorded next to every result.

## Final benchmark (2026-12-23)

The finished system on the production stack, through the web server (EXPERIMENT_LOG EXP-L-2):
searches 25 to 32 ms for one user (328 ms reranked), 41 to 57 requests a second for four users
on the fast methods, about 3 a second for new reranked questions (the CPU limit), repeats from
the cache in 12 to 48 ms, zero errors. Peak memory: API 840 MiB, worker 610 MiB, PostgreSQL
89 MiB, Redis 10 MiB, web 17 MiB. Summary in the [engineering report](ENGINEERING_REPORT.md).
