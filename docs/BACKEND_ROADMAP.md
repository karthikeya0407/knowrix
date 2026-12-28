# Backend Roadmap

The Knowrix backend is built in 20 phases, in order. A phase is complete only after its tests
pass, its documentation is updated, a completion report is written, and the user approves the
gate with **"PHASE COMPLETED — START NEXT PHASE"**.

Dependencies are added only when the phase that needs them begins (TECHNICAL_DECISIONS TD-015).

| # | Phase | Deliverable | Status |
|---|---|---|---|
| 1 | Backend Architecture and Foundation | Working FastAPI app: config, logging, errors, health, tests | Complete (approved 2026-12-05) |
| 2 | Database Architecture and Persistence | Migrated, tested PostgreSQL schema (SQLAlchemy 2.0, Alembic) | Complete (approved 2026-12-07) |
| 3 | Authentication and Authorization | Registration, login, access/refresh tokens, roles | Complete (approved 2026-12-07) |
| 4 | Document Management API | Upload, list, get, delete, versioning, ownership checks | Complete (approved 2026-12-08) |
| 5 | Document Ingestion Pipeline | Multi-format parsing, cleaning, deduplication, provenance | Complete (approved 2026-12-08) |
| 6 | Intelligent Chunking Engine | Configurable, measured chunking strategies | Complete (2026-12-20; the user then told Claude to carry on through the phases) |
| 7 | Embedding Engine and Vector Storage | Versioned embeddings in pgvector | Complete (2026-12-20, built by Claude) |
| 8 | Dense Retrieval Engine | Semantic search with Recall@K, Precision@K, MRR, NDCG@K | Complete (2026-12-20, built by Claude) |
| 9 | Sparse Retrieval Engine | PostgreSQL full-text / BM25-style search | Complete (2026-12-20, built by Claude) |
| 10 | Hybrid Retrieval and RRF | Benchmarked dense + sparse fusion | Complete (2026-12-20, built by Claude) |
| 11 | Cross-Encoder Reranking | Reranking with measured quality and latency | Complete (2026-12-21, built by Claude) |
| 12 | Context Assembly and LLM Integration | Grounded, streamed answers with token and cost tracking | Built (2026-12-21, by Claude); real-model check pending (API key) |
| 13 | Citation and Abstention Engine | Validated citations; abstains on weak evidence | Complete (2026-12-22, built by Claude); check on real answers pending |
| 14 | Evaluation Backend | Golden datasets, retrieval and generation metrics | Complete (2026-12-22, built by Claude); judged metrics pending (API key) |
| 15 | Background Processing and Job Management | Celery + Redis jobs with retries and status | Complete (2026-12-22, built by Claude) |
| 16 | Caching and Performance Engineering | Measured p50/p95 latency, throughput, cost per query | Complete (2026-12-22, built by Claude) |
| 17 | Observability and Monitoring | OpenTelemetry traces, Prometheus, Grafana | Complete (2026-12-22, built by Claude) |
| 18 | Security and Reliability Testing | Security and reliability test report | Complete (2026-12-23, built by Claude) |
| 19 | API Testing and Automated Quality Gates | GitHub Actions with required tests | Complete (2026-12-23, built by Claude); `main` protected by six required checks |
| 20 | Production Deployment and Final Audit | Deployable, documented, reviewed backend | Complete (2026-12-23, built by Claude) |

## Phase 1 scope (delivered)

Repository and dependency audit, Python compatibility check, configuration, environment
variables, FastAPI application with lifespan, structured logging, centralized error handling,
API versioning, health endpoints, CORS, the initial database interface, tests and documentation.
Report: [phase-reports/BACKEND_PHASE_1_REPORT.md](phase-reports/BACKEND_PHASE_1_REPORT.md).

## Phase 2 scope (delivered)

PostgreSQL 18 + pgvector in Docker Compose; async SQLAlchemy 2.0 with psycopg 3; connection
pooling; 13 models with UUID v7 keys, foreign keys, unique and check constraints, indexes,
timestamps and ownership columns; Alembic with the first migration; one session per request
with rollback on failure; repositories; database error handling (409 / 503); integration
tests against a separate migrated database; documentation.
Report: [phase-reports/BACKEND_PHASE_2_REPORT.md](phase-reports/BACKEND_PHASE_2_REPORT.md).
Schema: [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## Phase 3 scope (delivered)

Argon2id password hashing; JWT access tokens (HS256, 15 minutes); rotating refresh tokens
stored as hashes, with whole-session revocation on reuse; the `refresh_tokens` table and the
`user` / `administrator` roles (migration `839f67df9b62`); register, login, refresh, logout
and me endpoints; the first service layer; login and role guards; audit events for
authentication; 28 new tests (54 in total); documentation.
Report: [phase-reports/BACKEND_PHASE_3_REPORT.md](phase-reports/BACKEND_PHASE_3_REPORT.md).

## Phase 4 scope (delivered)

Six document endpoints under `/api/v1/documents` (upload, add a version, list, get, status,
delete), all requiring a login; ownership limited in every query, with 404 for other users'
documents and full access for administrators; uploads checked by extension and content (PDF,
DOCX, TXT, Markdown, HTML), size-limited while they arrive (413), stored on local disk under
generated names behind a `FileStorage` interface; versions with duplicate detection; audit
events for document actions; endpoints now read the app's own settings; python-multipart;
46 new tests (100 in total); no migration needed; documentation.
Report: [phase-reports/BACKEND_PHASE_4_REPORT.md](phase-reports/BACKEND_PHASE_4_REPORT.md).

## Phase 5 scope (delivered)

Text extraction from PDF (pdfplumber), DOCX (python-docx, with a ZIP bomb check), HTML
(Beautiful Soup) and TXT / Markdown; one cleaning function for all formats (NFKC, invisible
characters, hyphenated line ends); PDF running headers, footers and page numbers removed,
headings found by font size, tables kept; text stored as blocks with page, section and
position (`document_blocks`, migration `5ae1e4bc35c6`); title, author and counts as
metadata; scanned pages detected (OCR deferred, the user's decision); duplicate text pointed
out within one owner; processing in the background after each upload, tracked in
`processing_jobs`, with safe failure reasons, a process-again endpoint, a content endpoint
and recovery after a restart; 66 new tests (166 in total); documentation.
Report: [phase-reports/BACKEND_PHASE_5_REPORT.md](phase-reports/BACKEND_PHASE_5_REPORT.md).

## Phase 6 scope (delivered)

A chunking package independent of the database and the web framework (`app/chunking/`):
fixed, recursive, sentence and semantic strategies with overlap, metadata-aware grouping
(sections never mixed, tables kept whole when they fit), an approximate token counter and a
rule-based sentence splitter (no new dependencies; the user's decisions), semantic chunking
against an embedder interface with a stand-in embedder until Phase 7 (the user's decision);
every chunk an exact slice of the version's text with pages, section and block kinds; chunks
made in the ingestion job and saved before a document is `ready`; settings
`KNOWRIX_CHUNKING_*` / `KNOWRIX_CHUNK_*` with defaults recursive, 512, 64, metadata-aware
(the user's decision, provisional until Phase 8); `GET /documents/{id}/chunks` and
`POST /documents/{id}/chunks/preview` with chunk metrics; Experiment D part 1 (24
configurations, recorded in EXPERIMENT_LOG); 55 new tests (221 in total); no migration
needed; documentation.
Report: [phase-reports/BACKEND_PHASE_6_REPORT.md](phase-reports/BACKEND_PHASE_6_REPORT.md).

## Phase 7 scope (delivered)

An embedding package (`app/embeddings/`) behind an `EmbeddingModel` interface: fastembed on
ONNX Runtime (PyTorch is blocked by Smart App Control, TD-070), default
`BAAI/bge-small-en-v1.5` on the CPU (TD-072), a stand-in model for tests; every chunk embedded
in the ingestion job, vectors checked and normalised, a document `ready` only once every chunk
has its vector (TD-073); versions by Hugging Face revision, a backfill command for model
changes with pruning (TD-074); one `embeddings` table with a partial HNSW index per model
(migration `72fe9ed984fc`, TD-071) and a filtered nearest-neighbour query;
`GET /documents/{id}/embeddings`; semantic chunking with the real model; Experiment E part 1
and a vector index benchmark (HNSW against IVFFlat and exact search); 28 new tests (249 in
total); documentation.
Report: [phase-reports/BACKEND_PHASE_7_REPORT.md](phase-reports/BACKEND_PHASE_7_REPORT.md).

## Phase 8 scope (delivered)

A retrieval package (`app/retrieval/`) without web code: `DenseRetriever` (question embedded
with the chunks' model, nearest vectors through HNSW, 0–1 scores, timings) and one result
type for every future retriever (TD-075); `POST /api/v1/search` with top-K, minimum score,
document and file-type filters, the owner rule and no logging of questions; retrieval metrics
(Recall@K, Precision@K, MRR, NDCG@K) and evaluation against evidence passages (TD-076); a
45-question set about the project's own documentation; Experiment E part 2 (models and query
prefixes, EXP-E-2: bge-small without prefix stays, TD-077) and Experiment D part 2 (chunking,
EXP-D-2: the default stays); an end-to-end evaluation of the service (identical to exact
search, 23.7 ms p50 on the server), which found and fixed a connection-pool exhaustion under
bursts of uploads (TD-078); 30 new tests (279 in total); documentation.
Report: [phase-reports/BACKEND_PHASE_8_REPORT.md](phase-reports/BACKEND_PHASE_8_REPORT.md).

## Phase 9 scope (delivered)

Keyword (sparse) search: a stored generated `tsvector` per chunk with a GIN index, built by
one SQL function for chunks and questions (`english` words plus whole identifiers such as
`TD-075`), BM25 ranking computed in SQL with word statistics from the caller's own chunks,
OR matching with exact phrases in double quotes (migration `1e74b5a864ca`, TD-079);
`SparseRetriever` with the shared result type; `POST /search` with `"retriever": "sparse"`,
scores on each retriever's own scale and `min_score` for dense only (TD-080); one shared
visibility rule for both retrievers; a 25-question keyword set; Experiment A (EXP-A-1:
design, EXP-A-2: dense against sparse end to end); a scaling measurement (KI-048); 16 new
tests (295 in total); documentation.
Report: [phase-reports/BACKEND_PHASE_9_REPORT.md](phase-reports/BACKEND_PHASE_9_REPORT.md).

## Phase 10 scope (delivered)

Hybrid search: `POST /api/v1/search/hybrid` runs dense and sparse search concurrently (one
database session each), both with the shared visibility rule and filters, and fuses them with
`app/retrieval/fusion.py`: Reciprocal Rank Fusion by default (k 60, 20 candidates each, equal
weights) or weighted min-max scores, duplicates merged, each result with both retrievers'
ranks and scores, configurable per request and by settings (TD-081); Experiment G (23 fusion
variants on the live API's rankings, EXP-G-1) and Experiment B (dense, sparse and hybrid end
to end, EXP-B-1: all-question recall@10 0.80 / 0.78 → 0.89); 14 new tests (309 in total);
documentation.
Report: [phase-reports/BACKEND_PHASE_10_REPORT.md](phase-reports/BACKEND_PHASE_10_REPORT.md).

## Phase 11 scope (delivered)

Reranking: `POST /api/v1/search/retrieve`, the retrieval step answers will use: hybrid
candidates reranked by a local cross-encoder (`RerankedRetriever`, `CrossEncoderReranker`),
default int8 ms-marco MiniLM-L-6 over the top 10 candidates, switchable per request, 503 on a
model failure, each result with its dense, sparse and fused places (TD-082); int8 ONNX files
registered with fastembed; a test stand-in; Experiments C and H (7 models × 4 depths,
EXP-C-1 / EXP-H-1: all-question MRR 0.629 → 0.674 at 0.38 s) and an end-to-end run (MRR
+0.035 / +0.046, 389 ms p50); 13 new tests (322 in total); documentation.
Report: [phase-reports/BACKEND_PHASE_11_REPORT.md](phase-reports/BACKEND_PHASE_11_REPORT.md).

## Phase 12 scope (built; real-model check pending)

Answers with citations: `POST /api/v1/chat` (JSON or Server-Sent Events) and the conversation
endpoints; context selection (deduplication, the reranker's order, a 3,000-token budget), a
versioned prompt with one citable document per chunk, an `LLMProvider` interface with Claude
(`anthropic` SDK: streaming, retries, timeouts, refusal fallback) and a stand-in, answer
checking (every citation verified, uncited claims flagged, five statuses), token and cost
tracking, owner-only conversations with history (migration `2b4cc2151ef0`, TD-083); 20 new
tests (342 in total); documentation. **Waiting for the user's API key:** the first real
answers, their cost and latency, and Experiment I (KNOWN_ISSUES KI-057).
Report: [phase-reports/BACKEND_PHASE_12_REPORT.md](phase-reports/BACKEND_PHASE_12_REPORT.md).

## Phase 13 scope (delivered; real answers pending)

Evidence check before generation with measured cut-offs, abstention with reasons before and
after the model, conflict hints between sources, upload dates and stale, superseded or deleted
sources, citation passages (migration `9c12ae2e48ac`, TD-084); 30 unanswerable questions and
EXP-J-1; 31 new tests (373 in total); documentation. How well Claude itself recognises
unanswerable questions is measured once the API key exists (KNOWN_ISSUES KI-057).
Report: [phase-reports/BACKEND_PHASE_13_REPORT.md](phase-reports/BACKEND_PHASE_13_REPORT.md).

## Phase 14 scope (delivered; judged metrics pending)

Versioned golden datasets (hashed, frozen), evaluation runs in the background for retrieval or
whole answers (the code of `POST /chat`), each question's result stored, run settings and
documents recorded, comparisons with a paired bootstrap, context, citation and abstention
metrics, a Claude judge for faithfulness, answer relevance and citation support, spending
limits, administrators only and a management command to make one (migration `0049f1c5171d`,
TD-085); EXP-K-1 (the benchmark through the API); 32 new tests (405 in total); documentation.
**Waiting for the user's API key:** the judged metrics and the real answers (KNOWN_ISSUES KI-057,
KI-066).
Report: [phase-reports/BACKEND_PHASE_14_REPORT.md](phase-reports/BACKEND_PHASE_14_REPORT.md).

## Phase 15 scope (delivered)

Redis (Docker, password, append-only) and Celery workers; two jobs per version (ingestion,
then embedding), claimed under locks so repeated messages are harmless; heartbeats, takeover of
abandoned jobs and a sweep for lost work; retries with growing waits and dead letters;
evaluation runs in the worker; document status with jobs; `GET /jobs`, `POST /jobs/{id}/retry`,
`GET /jobs/workers`; a `queue` readiness check; hourly clean-up of expired tokens and unused
files (migration `da1f4036589e`, TD-086); 20 new tests (425 in total); live check with a real
worker; documentation.
Report: [phase-reports/BACKEND_PHASE_15_REPORT.md](phase-reports/BACKEND_PHASE_15_REPORT.md).

## Phase 16 scope (delivered)

Caching in Redis of question vectors, search results (invalidated by a fingerprint of the
searched documents) and answers; rate limits per address for sign-in and per user for
expensive work; a storage quota and a daily spending limit per user; password hashing off the
event loop; `GET /system/stats`; a load test and query plans (EXP-L-1: reranked searches 25×
faster when repeated, answers free when repeated; uncached work unchanged; no index needed at
this size) (TD-087, TD-088); 18 new tests (443 in total); documentation.
Report: [phase-reports/BACKEND_PHASE_16_REPORT.md](phase-reports/BACKEND_PHASE_16_REPORT.md).

## Phase 17 scope (delivered)

OpenTelemetry traces (one per request; spans for embedding, dense, sparse, fusion, reranking,
context, the model call with GenAI conventions, and processing jobs in the upload's trace) and
metrics (request latency, steps, tokens, cost, answers, cache, refusals, jobs, errors, health);
`X-Trace-ID` and trace IDs in logs; a health monitor; Jaeger, Prometheus with 8 alert rules and
Grafana with a provisioned dashboard in a Compose profile (TD-089); 9 new tests (452 in total);
live check; documentation.
Report: [phase-reports/BACKEND_PHASE_17_REPORT.md](phase-reports/BACKEND_PHASE_17_REPORT.md).

## Phase 18 scope (delivered)

Every scenario of the master instruction tested (invalid authentication, unauthorized requests,
cross-user access, malicious and oversized uploads, invalid requests, SQL injection, rate-limit
bypass, database and Redis disconnection, model timeouts, worker crashes, duplicate jobs,
partial ingestion failures), with fixes for what the audit found: database timeouts, an answer
deadline, security headers, IDs on 500s (TD-090); 21 new tests (473 in total); live database
outages; `pip-audit`; [the security and reliability report](SECURITY_RELIABILITY_REPORT.md).
Report: [phase-reports/BACKEND_PHASE_18_REPORT.md](phase-reports/BACKEND_PHASE_18_REPORT.md).

## Phase 19 scope (delivered)

GitHub Actions on every push and pull request: lint, unit and integration tests (pgvector
service, two parallel groups), coverage of at least 88%, dependency audit; an evaluation
regression gate when retrieval or generation changes, against a committed baseline; the API
contract snapshot; an end-to-end journey test (TD-091). Branch protection on `main` requires
the six CI checks before merging.
Report: [phase-reports/BACKEND_PHASE_19_REPORT.md](phase-reports/BACKEND_PHASE_19_REPORT.md).

## Phase 20 scope (delivered)

A production image with the models inside (checksums verified), a hardened Compose stack
(internal data network, read-only non-root containers, migrations before start), a production
settings check, a least-privilege database role, checked backups with a tested restore, rollback
by image tag (tested), a job time limit, HSTS, database TLS settings, a smoke test run in CI, the
deployment guide and the final architecture and security review (TD-092).
Report: [phase-reports/BACKEND_PHASE_20_REPORT.md](phase-reports/BACKEND_PHASE_20_REPORT.md);
guide: [DEPLOYMENT.md](DEPLOYMENT.md); review: [FINAL_AUDIT.md](FINAL_AUDIT.md).

## After the backend

- **Real-model evaluation** (needs the user's Anthropic API key and a budget approval): real
  answers, the judged metrics, Experiment I, prompt-injection checks (KI-057, KI-066).
- **Hosting** (a paid choice for the user): any Linux server with Docker runs the stack as
  DEPLOYMENT.md describes.
- **The frontend** (React), which will also move the refresh token into an `HttpOnly` cookie.

## Required experiments

The experiments A–J and their planned phases are listed in [ROADMAP.md](ROADMAP.md); results go
in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md). With the backend numbering: chunking (6), embedding
models (7–8), dense vs sparse (9), hybrid (10), reranking (11), context budgets (12),
abstention (13).
