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
| 5 | Document Ingestion Pipeline | Multi-format parsing, cleaning, deduplication, provenance | **In progress** |
| 6 | Intelligent Chunking Engine | Configurable, measured chunking strategies | Not started |
| 7 | Embedding Engine and Vector Storage | Versioned embeddings in pgvector | Not started |
| 8 | Dense Retrieval Engine | Semantic search with Recall@K, Precision@K, MRR, NDCG@K | Not started |
| 9 | Sparse Retrieval Engine | PostgreSQL full-text / BM25-style search | Not started |
| 10 | Hybrid Retrieval and RRF | Benchmarked dense + sparse fusion | Not started |
| 11 | Cross-Encoder Reranking | Reranking with measured quality and latency | Not started |
| 12 | Context Assembly and LLM Integration | Grounded, streamed answers with token and cost tracking | Not started |
| 13 | Citation and Abstention Engine | Validated citations; abstains on weak evidence | Not started |
| 14 | Evaluation Backend | Golden datasets, retrieval and generation metrics | Not started |
| 15 | Background Processing and Job Management | Celery + Redis jobs with retries and status | Not started |
| 16 | Caching and Performance Engineering | Measured p50/p95 latency, throughput, cost per query | Not started |
| 17 | Observability and Monitoring | OpenTelemetry traces, Prometheus, Grafana | Not started |
| 18 | Security and Reliability Testing | Security and reliability test report | Not started |
| 19 | API Testing and Automated Quality Gates | GitHub Actions with required tests | Not started |
| 20 | Production Deployment and Final Audit | Deployable, documented, reviewed backend | Not started |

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

## Phase 5 preview

- **Builds on Phase 4:** stored files (`FileStorage`), `document_versions`, and the document
  `status` (`uploaded` → `processing` → `ready` / `failed`).
- **Builds on Phase 2:** the `processing_jobs` table.
- **New:** reading text out of PDF, DOCX, TXT, Markdown and HTML files; cleaning and
  normalising the text; recording where each piece of text came from (provenance);
  deduplication.
- **Must handle:** limits on DOCX decompression (KNOWN_ISSUES KI-024), damaged or
  password-protected files, and files with no extractable text.
- **Decisions to make:** which parsing libraries to use (each justified and tested against
  Smart App Control in a throwaway environment first), and whether processing runs inside the
  request for now or waits for background jobs (Phase 15).

## Required experiments

The experiments A–J and their planned phases are listed in [ROADMAP.md](ROADMAP.md); results go
in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md). With the backend numbering: chunking (6), embedding
models (7–8), dense vs sparse (9), hybrid (10), reranking (11), context budgets (12),
abstention (13).
