# Changelog

All notable changes to this project are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- 2026-11-29: Repository initialised on branch `main`.
- 2026-11-29: `.python-version` pinning Python 3.12.
- 2026-11-29: `.gitignore` (secrets, Python, Node, local data, editor files).
- 2026-11-29: `.gitattributes` (LF line endings, binary file handling).
- 2026-11-29: `.vscode/settings.json` (LF, final newline, Ruff format on save).
- 2026-11-29: README and project documentation in `docs/`.
- 2026-11-30: Phase 0 completion report (`docs/phase-reports/PHASE_0_REPORT.md`).
- 2026-11-30: Backend project (`backend/pyproject.toml`, `uv.lock`), Python 3.12 pin.
- 2026-11-30: Settings (`app/core/config.py`) and `backend/.env.example`.
- 2026-12-02: Structured logging with request IDs (`app/core/logging_config.py`).
- 2026-12-02: Centralized error handling and error format (`app/core/exceptions.py`).
- 2026-12-02: Health endpoints `GET /api/v1/health` and `GET /api/v1/health/ready`.
- 2026-12-02: Request ID and access-log middleware (`app/core/middleware.py`).
- 2026-12-02: Application factory, lifespan and CORS (`app/main.py`); v1 router.
- 2026-12-05: Database interface (`app/db/interface.py`); shutdown closes the database.
- 2026-12-05: Test suite (15 tests), pytest and Ruff configuration.
- 2026-12-05: Backend docs: BACKEND_ROADMAP, BACKEND_ARCHITECTURE, DATABASE_SCHEMA,
  API_DOCUMENTATION, SECURITY, TESTING_REPORT, PERFORMANCE_REPORT; Backend Phase 1 report.
- 2026-12-05: PostgreSQL 18 + pgvector in Docker Compose (`docker-compose.yml`, root
  `.env.example`); database settings; `PostgresDatabase` with a connection pool, attached to
  readiness.
- 2026-12-05: Dependencies SQLAlchemy 2.0.59 (async), psycopg 3.3.9, Alembic 1.20.1;
  2026-12-06: pgvector 0.5.1.
- 2026-12-06: 13 database models (`app/models/`) and Alembic with the first migration
  `5d4173b6cd21` (all tables, plus the `vector` extension).
- 2026-12-06: Session per request (`app/db/session.py`), repositories (`app/repositories/`),
  409 for database rule violations, 503 for database outages.
- 2026-12-06: Integration tests against a separate `knowrix_test` database (26 tests in total).
- 2026-12-07: Phase 2 documentation: DATABASE_SCHEMA rewritten, TD-024 to TD-033, KI-010 to
  KI-013; Backend Phase 2 report.
- 2026-12-07: Dependencies argon2-cffi 25.1.0, PyJWT 2.15.1, email-validator 2.4.0.
- 2026-12-07: JWT settings (`KNOWRIX_JWT_SECRET_KEY`, token lifetimes) and their
  `.env.example` entries; the app refuses to start without a secret.
- 2026-12-07: Password hashing and token helpers (`app/core/security.py`).
- 2026-12-07: Migration `839f67df9b62`: `refresh_tokens` table; roles `user` and
  `administrator`.
- 2026-12-07: Repositories for refresh tokens and audit events; `UserRepository.get_with_role`.
- 2026-12-07: First service layer (`app/services/auth.py`), login and role guards
  (`app/api/dependencies.py`).
- 2026-12-07: Endpoints `POST /api/v1/auth/register`, `/login`, `/refresh`, `/logout` and
  `GET /api/v1/auth/me`.
- 2026-12-07: 28 new tests (54 in total).
- 2026-12-07: Phase 3 documentation: TD-034 to TD-040, KI-014 to KI-020; Backend Phase 3
  report.
- 2026-12-07: Dependency python-multipart 0.0.34.
- 2026-12-07: Upload settings `KNOWRIX_UPLOAD_DIR` and `KNOWRIX_MAX_UPLOAD_BYTES` and their
  `.env.example` entries.
- 2026-12-07: Errors `InvalidFileError` (422), `UnsupportedFileTypeError` (415),
  `PayloadTooLargeError` (413).
- 2026-12-07: Upload checks (`app/core/files.py`) and local file storage
  (`app/core/storage.py`).
- 2026-12-07: `BodySizeLimitMiddleware`: oversized requests get 413 in the JSON error format.
- 2026-12-07: Document repositories, schemas and `DocumentService`.
- 2026-12-07: Endpoints `POST /api/v1/documents/upload`, `POST /api/v1/documents/{id}/versions`,
  `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `GET /api/v1/documents/{id}/status`,
  `DELETE /api/v1/documents/{id}`.
- 2026-12-07: Audit events `document.uploaded`, `document.version_added`, `document.deleted`.
- 2026-12-07: 46 new tests (100 in total).
- 2026-12-07: Phase 4 documentation: TD-041 to TD-048, KI-021 to KI-024; Backend Phase 4
  report.
- 2026-12-08: Dependencies pdfplumber 0.11.11, python-docx 1.2.0, beautifulsoup4 4.15.0.
- 2026-12-08: Migration `5ae1e4bc35c6`: `document_blocks` table; `text_hash` and
  `extracted_metadata` on `document_versions`.
- 2026-12-08: Setting `KNOWRIX_INGESTION_MAX_PAGES` (default 2000) and its `.env.example`
  entry.
- 2026-12-08: Ingestion package `app/ingestion/`: text cleaning, PDF, Word, HTML, Markdown and
  text parsers, and `extract_document` (positions, text hash, metadata); scanned PDFs
  detected.
- 2026-12-08: `IngestionRunner` (background processing with job tracking) and startup
  recovery of interrupted jobs (`app/services/ingestion.py`).
- 2026-12-08: `FileStorage.load`; repositories for text blocks and processing jobs.
- 2026-12-08: Endpoints `POST /api/v1/documents/{id}/process` and
  `GET /api/v1/documents/{id}/content`.
- 2026-12-08: Audit events `document.processed`, `document.processing_failed`,
  `document.processing_requested`.
- 2026-12-08: `tests/pdf_factory.py` and 66 new tests (166 in total).
- 2026-12-08: Phase 5 documentation: TD-049 to TD-059, KI-025 to KI-032; Backend Phase 5
  report.
- 2026-12-20: Chunking package `app/chunking/`: fixed, recursive, sentence and semantic
  strategies with overlap and metadata-aware grouping; approximate token counter; rule-based
  sentence splitter; stand-in embedder; chunk metrics.
- 2026-12-20: Settings `KNOWRIX_CHUNKING_STRATEGY`, `KNOWRIX_CHUNK_SIZE_TOKENS`,
  `KNOWRIX_CHUNK_OVERLAP_TOKENS`, `KNOWRIX_CHUNKING_METADATA_AWARE` and their `.env.example`
  entries.
- 2026-12-20: `ChunkRepository`; `DocumentBlockRepository.all_for_version`.
- 2026-12-20: Endpoints `GET /api/v1/documents/{id}/chunks` and
  `POST /api/v1/documents/{id}/chunks/preview`.
- 2026-12-20: `experiments/chunking_comparison.py` and Experiment D part 1 (EXP-D-1).
- 2026-12-20: 55 new tests (221 in total).
- 2026-12-20: Phase 6 documentation: TD-060 to TD-068, KI-033 to KI-039, EXP-D-1; Backend
  Phase 6 report.
- 2026-12-20: Dependency fastembed 0.10.0 (with onnxruntime 1.32.0, tokenizers, numpy,
  huggingface-hub) (TD-070).
- 2026-12-20: Embedding package `app/embeddings/`: `EmbeddingModel` interface, `FastEmbedModel`
  (default `BAAI/bge-small-en-v1.5`, 384 dimensions), a stand-in model for tests, vector
  checks, per-model HNSW index helpers, and the backfill command
  `python -m app.embeddings.backfill [--prune]` (TD-071 to TD-074).
- 2026-12-20: Settings `KNOWRIX_EMBEDDING_PROVIDER`, `_MODEL`, `_BATCH_SIZE`, `_CACHE_DIR`,
  `_THREADS`; `backend/.models/` (downloaded models) ignored by Git.
- 2026-12-20: Migration `72fe9ed984fc`: `ix_embeddings_model` and the HNSW index for
  bge-small.
- 2026-12-20: `EmbeddingRepository` with a filtered nearest-neighbour query (`nearest_query`).
- 2026-12-20: Endpoint `GET /api/v1/documents/{id}/embeddings`.
- 2026-12-20: `experiments/embedding_comparison.py` (Experiment E part 1, EXP-E-1) and
  `experiments/vector_index_benchmark.sql`.
- 2026-12-20: 28 new tests (249 in total).
- 2026-12-20: Phase 7 documentation: TD-070 to TD-074, KI-040 to KI-045, EXP-E-1; Backend
  Phase 7 report.
- 2026-12-20: Retrieval package `app/retrieval/`: `DenseRetriever`, shared result type
  `RetrievedChunk`, retrieval metrics (Precision@K, Recall@K, MRR, NDCG@K) and evaluation
  against evidence passages (TD-075, TD-076).
- 2026-12-20: Endpoint `POST /api/v1/search` (dense retrieval with top-K, minimum score,
  document and file-type filters); `SearchService`.
- 2026-12-20: Settings `KNOWRIX_EMBEDDING_QUERY_PREFIX`, `KNOWRIX_SEARCH_DEFAULT_TOP_K`,
  `KNOWRIX_SEARCH_HNSW_EF_SEARCH`.
- 2026-12-20: Question set `backend/evaluation/datasets/knowrix_docs_v1.json` (45 questions,
  73 evidence passages in `docs/` at `f0aabfe`) and `experiments/retrieval_evaluation.py`.
- 2026-12-20: Experiments EXP-E-2 (models and query prefixes) and EXP-D-2 (chunking) on
  search quality; the defaults stay (TD-077).
- 2026-12-20: Keyword (sparse) search: `POST /api/v1/search` with `"retriever": "sparse"`,
  BM25 over PostgreSQL full-text search with whole identifiers and exact phrases
  (`SparseRetriever`, `TextSearchRepository`; TD-079, TD-080).
- 2026-12-20: Migration `1e74b5a864ca`: SQL functions `knowrix_identifiers` and
  `knowrix_search_vector`, generated column `chunks.search_vector`, GIN index.
- 2026-12-20: Settings `KNOWRIX_SEARCH_BM25_K1`, `KNOWRIX_SEARCH_BM25_B`.
- 2026-12-20: Question set `knowrix_keywords_v1.json` (25 keyword questions);
  `experiments/sparse_variants.py`; the service evaluation compares retrievers and question
  sets (EXP-A-1, EXP-A-2).
- 2026-12-20: Hybrid search: `POST /api/v1/search/hybrid` runs dense and sparse search
  concurrently and fuses them (RRF k 60, 20 candidates each by default, or weighted min-max
  scores), with each retriever's rank and score per result (`fusion.py`, `HybridRetriever`;
  TD-081).
- 2026-12-20: Settings `KNOWRIX_SEARCH_HYBRID_METHOD`, `KNOWRIX_SEARCH_RRF_K`,
  `KNOWRIX_SEARCH_HYBRID_CANDIDATES`, `KNOWRIX_SEARCH_HYBRID_DENSE_WEIGHT`,
  `KNOWRIX_SEARCH_HYBRID_SPARSE_WEIGHT`.
- 2026-12-20: `experiments/fusion_variants.py` (EXP-G-1); the service evaluation can run
  hybrid search (EXP-B-1).
- 2026-12-20: Reranking: `POST /api/v1/search/retrieve` (hybrid candidates reranked by a
  local cross-encoder, top K; switchable per request), `app/retrieval/rerank.py`
  (`CrossEncoderReranker`, int8 ms-marco models registered with fastembed, test stand-in)
  and `app/retrieval/pipeline.py` (`RerankedRetriever`; TD-082).
- 2026-12-20: Settings `KNOWRIX_RERANK_ENABLED`, `_PROVIDER`, `_MODEL`, `_CANDIDATES`,
  `_MAX_TOKENS`, `_THREADS`.
- 2026-12-20: `experiments/rerank_variants.py` (EXP-C-1, EXP-H-1).
- 2026-12-21: Answers with citations: `POST /api/v1/chat` (JSON or Server-Sent Events) and
  `GET /api/v1/chat/conversations`, `/{id}`, `/{id}/messages`; `app/generation/` (context
  selection, prompt `answer-v1`, provider interface with Claude and a stand-in, answer
  checking, cost) and `ChatService` (TD-083).
- 2026-12-21: Dependency `anthropic` 2.23.0 (Anthropic's official SDK).
- 2026-12-21: Migration `2b4cc2151ef0`: answer cost, cache tokens, stop reason and metadata on
  `messages`; positions on `citations`.
- 2026-12-21: Settings `KNOWRIX_LLM_*`, `KNOWRIX_ANTHROPIC_API_KEY`, `KNOWRIX_CHAT_*`;
  `backend/scripts/set_anthropic_key.ps1` saves the key from a hidden prompt.
- 2026-12-22: Abstention (TD-084): `app/generation/evidence.py`, `abstention.py`,
  `conflicts.py`, `app/repositories/evidence.py`; answers carry `evidence`, `abstention` and
  `conflicts`, sources `uploaded_at` and `stale`, citations `passage` and `source_status`.
- 2026-12-22: Migration `9c12ae2e48ac` (`citations.passage`); settings `KNOWRIX_EVIDENCE_*`,
  `KNOWRIX_CHAT_WITHHOLD_UNCITED`, `KNOWRIX_CHAT_STALE_AFTER_DAYS`.
- 2026-12-22: 30 unanswerable questions (`knowrix_unanswerable_v1.json`) and
  `experiments/abstention_thresholds.py` (EXP-J-1).
- 2026-12-22: Phase 14: the evaluation backend (TD-085): `POST /evaluation/datasets` (frozen,
  hashed versions), `POST /evaluation/run` (retrieval or answer runs, background, one at a
  time, spending limit), `GET /evaluation/runs`, `/runs/{id}`, `/runs/{id}/results`,
  `GET /evaluation/compare` (paired bootstrap); metrics for context, citations, abstention and,
  with the Claude judge (`judge-v1`), faithfulness, answer relevance and citation support;
  table `evaluation_results` and new run columns (migration `0049f1c5171d`); error code
  `invalid_request`; settings `KNOWRIX_EVALUATION_*` and `KNOWRIX_GIT_COMMIT`; management
  command `python -m app.admin` (KI-016); EXP-K-1 and `experiments/evaluation_benchmark.py`;
  32 tests.
- 2026-12-22: Phase 15: background jobs (TD-086): Redis in `docker-compose.yml`; Celery 5.7
  and redis 8.2; the worker (`python -m celery -A app.worker worker --pool threads`);
  retries with growing waits, heartbeats, takeover of abandoned jobs, a sweep for lost work,
  dead letters; `GET /jobs`, `POST /jobs/{id}/retry`, `GET /jobs/workers`; a `queue`
  readiness check; settings `KNOWRIX_TASK_BACKEND`, `KNOWRIX_REDIS_*`, `KNOWRIX_JOB_*`,
  `KNOWRIX_WORKER_CONCURRENCY`; migration `da1f4036589e`; hourly clean-up of expired refresh
  tokens (KI-018) and unused stored files (KI-021), `KNOWRIX_CLEANUP_*`; 20 tests.

- 2026-12-22: Phase 16: caching (TD-087) of question vectors, search results and answers in
  Redis, invalidated by a fingerprint of the searched documents; `cached` on search responses
  and `answer_cached` on answers; rate limits (TD-088) with 429 `rate_limited`; a storage quota
  (422 `quota_exceeded`) and a daily spending limit (429 `spending_limit`) per user;
  `GET /system/stats`; settings `KNOWRIX_CACHE_*`, `KNOWRIX_RATE_LIMIT*`,
  `KNOWRIX_STORAGE_QUOTA_BYTES`, `KNOWRIX_CHAT_DAILY_SPEND_LIMIT_USD`;
  `experiments/load_test.py` and `query_plans.py` (EXP-L-1); 18 tests.

- 2026-12-22: Phase 17: observability (TD-089): OpenTelemetry traces (one per request,
  spans for every step, GenAI attributes on model calls, jobs in the upload's trace) and
  metrics (`GET /metrics` and OTLP push); `X-Trace-ID` on responses and trace IDs in logs; a
  health monitor; Compose profile `observability` with Jaeger, Prometheus (8 alert rules) and
  Grafana (a 27-panel dashboard); settings `KNOWRIX_TRACING_*`, `KNOWRIX_OTLP_*`,
  `KNOWRIX_METRICS_*`, `KNOWRIX_HEALTH_MONITOR_SECONDS`; 9 tests.

- 2026-12-23: Phase 18: security and reliability audit (TD-090) and its report
  (`docs/SECURITY_RELIABILITY_REPORT.md`); database connect and statement timeouts; an overall
  deadline per answer; security headers; 21 tests generated from the routes or aimed at
  failures.

- 2026-12-23: Phase 19: GitHub Actions (TD-091): `ci.yml` (lint, unit and integration tests
  with coverage of at least 88%, dependency audit) and `evaluation.yml` (evaluation regression
  gate with a committed baseline); the API contract snapshot; an end-to-end journey test;
  pytest-cov; `KNOWRIX_REQUIRE_DATABASE` for CI.

- 2026-12-23: Phase 20 (TD-092): production image (`backend/Dockerfile`, models inside and
  checksum-verified), production stack (`docker-compose.prod.yml`), `deploy/` (settings
  generator, smoke test, backup, restore), least-privilege database role
  (`app/db/app_role.py`), production settings check, job time limit, HSTS, database TLS
  settings, `commit` on `/health`, a CI job for the image and stack;
  [DEPLOYMENT.md](DEPLOYMENT.md) and [FINAL_AUDIT.md](FINAL_AUDIT.md).

- 2026-12-23: Frontend Phase 1 (TD-093): `frontend/` (Vite, React, TypeScript, Tailwind) with
  the design system, a typed API client generated from the contract, sign-in and registration
  with an HttpOnly refresh cookie (new `"session": "cookie"` login mode in the API), the app
  shell, the documents list with upload; 15 frontend tests; a frontend CI job;
  [FRONTEND_ROADMAP.md](FRONTEND_ROADMAP.md).

- 2026-12-23: Frontend Phase 2: uploads with progress (several files, drag and drop, checked
  before sending), the document page (processing steps, text, search pieces, versions, new
  versions, "read it again", deletion with confirmation), paging of the documents list; 10 new
  frontend tests.

- 2026-12-23: Frontend Phase 3: the Ask page (conversations, answers streamed over server-sent
  events, the evidence margin with highlighted passages linked to citation numbers, "not found"
  answers, notes for partly supported answers and conflicts, history, stopping an answer, asking
  one document from its page); Ask is the first page after sign-in; 10 new frontend tests.

- 2026-12-23: Frontend Phase 4: the Search page (four ways of searching, one at a time with
  where the others placed each passage, or side by side with the same passage outlined in every
  column; document and file-type filters; the search kept in the address) and the home page (a
  public page explaining Nexora; for members, a question box, recent conversations and the
  documents' status). Sign-in now opens the home page. Quotes are found in their passages
  regardless of whitespace. 9 new frontend tests.

- 2026-12-23: Frontend Phase 5: administrator pages. Evaluation (runs with headline results,
  starting a run, question sets added from JSON files, each run's results question by question,
  two runs compared with verdicts in words and 95% intervals) and Operations (workers, job
  counts, jobs that failed for good with "Retry", cache, rate limits and database connections).
  Metric names in plain words. 7 new frontend tests.

- 2026-12-23: Frontend Phase 6 (TD-094): the `web` service (nginx, unprivileged, read-only)
  serves the app and forwards `/api` in the production stack; a strict content security policy
  and security headers; access logs without query strings; browser tests (Playwright) with an
  accessibility scan in the required production CI job; refreshing a session has its own rate
  limit; two Ask page bugs found by the browser tests fixed.

- 2026-12-23: Final phase: the final benchmark on the production stack (EXPERIMENT_LOG EXP-L-2),
  [ENGINEERING_REPORT.md](ENGINEERING_REPORT.md), README rewritten for readers new to the
  project with screenshots (`docs/images`, made by `frontend/scripts/screenshots.spec.ts`).

- 2026-12-23: Production settings renamed to `PROD_` names so a development `.env` loaded into a
  terminal cannot override them (KI-098); `deploy/make_env.py` converts existing files, values
  kept.

- 2026-12-23: Word files: short all-bold or all-capital lines are read as headings, so documents
  formatted by hand (résumés) are split into sections; a heading at the very end joins the
  section before instead of becoming an empty piece (KI-099).

- 2026-12-23: PDFs: short all-bold or all-capital lines in the body font are headings too
  (KI-099). The stand-in model (no API key) quotes the sentence that best matches the question
  instead of the first one, and skips fragments such as an initial. The key script saves a
  production key with `-Production`.

- 2026-12-23: Evidence check: a question naming the section of its best passage is asked
  (marked weak) instead of refused; request words such as "details" are not topic words; chunks
  record every section they touch (KI-100).

- 2026-12-23: Renamed **Nexora** (was Knowrix) in the app, the API title, the documentation,
  alerts and dashboards, and the screenshots; the GitHub repository becomes
  `karthikeya0407/nexora`. Technical names keep `knowrix` (TD-095).
- 2026-12-23: A public showcase site in `site/` (static, published to GitHub Pages by
  `.github/workflows/pages.yml`): a replay of Nexora answering with highlighted sources, the
  pipeline, the benchmark results, screenshots and the stack.

- 2026-12-28: Evidence check: a question may name the section of any of the three best
  passages, not only the best one (KI-101).

- 2026-12-28: UI refresh. Sidebar with icons, a brand mark and initials (one compact row on
  phones). Home: a larger ask box, topics to ask about taken from the documents' own headings,
  and a document list with status. Ask: the same topics to start, progress steps while
  answering, answers keep the model's paragraphs, bullets and bold, a support label and Copy
  button, and "Not found" suggests topics the documents do cover. README screenshots retaken.

- 2026-12-28: An interactive backdrop behind every page: notepaper dots, slow yellow and green
  colour washes, and a warm "reading lamp" that follows the mouse and brings the dots out
  beneath it. Still on touch screens and with reduced motion; the sidebar is frosted glass.

- 2026-12-28: The public home page redesigned in the "Timeless Classic" palette (forest green,
  charcoal, antique gold, lavender): a grained dark hero with a gradient headline beside a live
  preview of an answer and two signal cards, a "Built on" strip, step cards, and the benchmark as
  a dashboard of cards. The backdrop's mouse-following light is removed.

- 2026-12-28: The whole app in the "Timeless Classic" palette: forest pages, charcoal cards and
  inputs, lavender text and primary buttons, quotes highlighted in a deepened gold, light gold
  for supported and ready, a light red for errors; film grain on the backdrop. Every pairing is
  at least 4.5:1; axe (WCAG 2.1 AA) finds no violations on any page. Screenshots retaken.

- 2026-12-28: The showcase site is published at https://karthikeya0407.github.io/nexora/ (GitHub
  Pages, deployed by `.github/workflows/pages.yml`); linked from the README.

- 2026-12-28: Page transitions: each new page fades in while rising 8 px (0.28 s); the sidebar
  stays still, every /ask address counts as one page so a streaming answer is never restarted,
  and reduced motion turns it off. Browser tests and screenshots run with reduced motion.

- 2026-12-28: A new palette across the app, the home page and the showcase site: black
  #000000, rust #87410F (the highlighter), copper #AB6530 (accents), grey #BEBEBE and light
  grey #EAEAEA, with panels #1A1A1A and copper lightened to #D38F57 for small text. Tokens are
  now named by role (night, panel, rust, accent, light, grey). axe (WCAG 2.1 AA): no
  violations on any app page or the site. Screenshots retaken.

- 2026-12-28: A monochrome palette across the app, the home page and the showcase site: white
  #FFFFFF, black #000000, dark grey #4B4B4B (lines, the highlighter), grey #9E9E9E (secondary
  text) and light grey #CFCFCF (small accents), with panels #222222; errors stay a soft red.
  Fully supported answers now show "Backed by your documents" (the API calls them answered).
  axe (WCAG 2.1 AA): no violations on any app page or the site. The dot grid and film grain are
  removed everywhere: plain black with only a soft glow.

- 2026-12-28: Invite-only sign-up (`KNOWRIX_REGISTRATION_INVITE_CODE`; an "Invite code" field on
  the sign-up page) and a free demo deployment for Hugging Face Spaces with Neon
  (`deploy/huggingface/`, TD-096).

- 2026-12-28: A free public address from the owner's PC through a Cloudflare quick tunnel
  (Compose profile `tunnel`), with invite-only sign-up and a $0.25 daily cap in the production
  stack (`PROD_REGISTRATION_INVITE_CODE`, `PROD_CHAT_DAILY_SPEND_LIMIT_USD`,
  `backend/scripts/set_invite_code.ps1`), TD-097.

- 2026-12-28: Renamed back to **Knowrix** everywhere (reverses the Nexora rename); the GitHub
  repository becomes `karthikeya0407/knowrix` again and the showcase site
  `karthikeya0407.github.io/knowrix` (TD-098).

- 2026-12-28: Published on Vercel at https://knowrix-woad.vercel.app, forwarding `/api` to this PC's
  tunnel (`deploy/vercel/deploy.py`, TD-099).

### Changed

- 2026-11-30: Concept lessons 3–7 moved to the phases that build each component (TD-011).
- 2026-11-30: PROJECT_STATUS updated with verified tool versions and drive space.
- 2026-11-30: Project renamed from `rag-platform` to **Knowrix** (TD-012).
- 2026-11-30: Development switched to the backend-first track (TD-013).
- 2026-11-30: Backend interpreter moved from CPython 3.15.1 to python.org 3.12.10 (TD-014).
- 2026-11-30: `fastapi[standard]` replaced by `fastapi` + `uvicorn[standard]` (TD-015).
- 2026-12-05: Dev HTTP client `httpx` replaced by `httpx2` (TD-022).
- 2026-12-05: Tests use a `FakeDatabase` (`tests/fakes.py`); the app uses PostgreSQL by default.
- 2026-12-06: Database engines hide query values in errors and logs (`hide_parameters`).
- 2026-12-06: `Database` Protocol extended with `session_factory`.
- 2026-12-06: Ruff treats `alembic` as a third-party package when sorting imports; tests may
  contain fake passwords (S105, S106 ignored in `tests/`).
- 2026-12-07: Errors can carry response headers; 401 responses send `WWW-Authenticate: Bearer`.
- 2026-12-07: Database tests use the `user` role created by the migration instead of creating
  their own.
- 2026-12-07: `create_app` accepts a `storage`; `AuditEventRepository.record` accepts
  `target_type` and `target_id`.
- 2026-12-07: Ruff rule `ASYNC240` ignored in `tests/` only.
- 2026-12-08: Uploads and new versions queue a processing job and start it after the
  response; `upload` and `add_version` return the job's ID to the endpoint.
- 2026-12-08: `GET /documents/{id}/status` includes `processing_error`; version responses
  include `page_count`.
- 2026-12-08: Phase 4 document tests use real PDFs built in memory; the status test expects
  `ready`.
- 2026-12-20: Processing also chunks the text; a document becomes `ready` only once its
  chunks are saved; a failed run removes the version's chunks. Versions record `chunk_count`
  and `chunking`; `document.processed` audit events record a `chunks` count.
- 2026-12-20: `/content`, `/chunks` and `/chunks/preview` share one "document is ready" check.
- 2026-12-20: Project moved to `D:\dev\knowrix`; uv's cache and Docker's disk image
  moved to D: as well (TD-069). Docs updated with the new paths.
- 2026-12-20: Processing also embeds every chunk; a document becomes `ready` only once every
  chunk has its vector, and fails with `embedding_failed` otherwise. Versions record
  `embedding`; `document.processed` audit events record an `embedded` count. Deleting a
  document now also deletes its embeddings.
- 2026-12-20: Semantic chunking (and its preview) uses the real embedding model instead of
  the stand-in (KI-035 fixed). `create_app` accepts an `embedder`.
- 2026-12-20: Alembic's autogenerate ignores the per-model HNSW indexes
  (`ix_embeddings_hnsw_*`).
- 2026-12-20: Claude now builds, tests, documents and commits each phase itself (the user's
  instruction); the user is asked only for keys, payments and paid choices.
- 2026-12-20: The nearest-chunk query also returns each chunk's document title, file name,
  content type and version number.
- 2026-12-20: A request's database session now closes before its background tasks run
  (TD-078).
- 2026-12-20: Search responses carry `ranking` (sparse) and may have `model: null`; a
  result's `score` scale depends on the retriever (TD-080). The visibility rule for searches
  moved to `app/repositories/search_scope.py`, shared by dense and sparse search.
- 2026-12-20: The corpus upload of the service evaluation is a reusable helper
  (`uploaded_corpus`); search responses may carry `fusion` and results `sources`.
- 2026-12-21: `fusion_settings`, `search_filters` and `model_errors_become_503` in
  `app/services/search.py` are shared with the chat service.
- 2026-12-22: Prompt `answer-v2` (upload dates, name the newer source). An answer without a
  valid citation is now `not_found` instead of `unverified`; `stop_reason` `no_context` became
  `not_asked`.
- 2026-12-22: Test databases can be suffixed, so test groups can run side by side.
- 2026-12-22: The answering steps of `POST /chat` moved to `AnswerEngine`
  (`app/services/answering.py`), shared with evaluation runs; the chat service keeps
  conversations, streaming and saving. The SDK's errors are mapped in one place
  (`claude_errors`). Question sets may mark single questions as unanswerable.
- 2026-12-22: Each version is processed by two jobs, `ingestion` then `embedding`; processing
  again creates a new job instead of reusing the old one. Document status lists the jobs.
  Startup recovery of jobs runs only with the inline backend.
- 2026-12-22: Password hashing and checking run in a worker thread (KI-014). Pytest uses
  `--import-mode=importlib`. The administrator search test names the documents it expects.
- 2026-12-22: The model provider is wrapped for tracing; retrievers' work moved into `_retrieve`
  behind a traced `retrieve`; the evaluation runner's measuring moved into `_measure`.
- 2026-12-23: Celery accepts JSON messages only (it already sent JSON by default).

### Fixed

- 2026-12-23: An unreachable database made requests wait about two minutes; now 5 s (F1). 500
  responses carry `X-Request-ID` (KI-007).

- 2026-12-06: Deleting a role still in use now returns a clean 409 instead of a NOT NULL
  error (`passive_deletes="all"`).
- 2026-12-07: Endpoints read the settings the app was created with instead of the cached
  `.env` settings (`get_app_settings`, TD-048).
- 2026-12-08: DOCX decompression is limited before parsing (KI-024 resolved).
- 2026-12-20: `test_deleting_a_user_deletes_their_documents` counts only its own user's
  documents, so it no longer fails when other tests leave documents behind.
- 2026-12-20: A burst of uploads (15 or more) exhausted the connection pool, so uploads
  answered 503 after 30 s and processing runs failed (KNOWN_ISSUES, Bugs).

### Security

- 2026-12-30: More loophole fixes (KI-107 to KI-109): at most two answers per user are written
  at once (`KNOWRIX_CHAT_MAX_CONCURRENT_PER_USER`), so parallel questions cannot pass the
  spending limit; `POST /auth/password` and `POST /auth/logout-everywhere` end every session
  at once, access tokens included (`users.sessions_valid_after`), with an Account page in the
  app; answers read only the asker's own documents, administrators' too.
- 2026-12-30: Loophole fixes (KI-103 to KI-106): a streamed answer the reader leaves, or that
  breaks part-way, is saved with its estimated cost and counts against the daily limit; a model
  without a price is priced as the configured one; limits for the whole server on accounts,
  daily spending and storage; wrong passwords pause one account for the rest of the hour from
  any address (the per-address sign-in limit is 30 a minute, since Vercel visitors share
  addresses); `python -m app.admin disable|enable` turns an account off and signs it out.
- 2026-12-23: Security headers on every response; audit tests for tokens, roles, other users'
  documents, injection, malformed input, uploads and rate limits; `pip-audit` run.

- 2026-12-22: Traces and metrics carry no questions, documents or answers; Grafana needs its
  generated password; every observability port is on 127.0.0.1.

- 2026-12-22: Rate limits on sign-in (per address) and expensive endpoints (per user); cached
  data is keyed by user and never executed when read.

- 2026-12-22: Redis listens on 127.0.0.1 only and needs a password; job messages carry only
  ids; job administration is for administrators only.

- 2026-12-22: Evaluation is for administrators only, and only the management command on the
  server can make an administrator (audited). Paid evaluation runs need a spending limit.

- 2026-12-20: Embeddings are computed locally (no document text leaves the machine);
  Hugging Face telemetry is off; PyTorch, blocked by Smart App Control, was not installed and
  Smart App Control stayed on (TD-070).
- 2026-12-08: Duplicate-text detection compares only the same owner's documents; ingestion
  logs and audit events never contain document text.
