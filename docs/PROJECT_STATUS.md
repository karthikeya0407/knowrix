# Project Status

_Last updated: 2026-12-23_

## Current phase

**The project is complete** (2026-12-23): 20 backend phases, 6 frontend phases and the final
benchmarking and engineering report. Report:
[ENGINEERING_REPORT.md](ENGINEERING_REPORT.md); final phase:
[phase-reports/FINAL_REPORT.md](phase-reports/FINAL_REPORT.md).

**Left for the owner:** the Anthropic API key and a budget approval, to measure real answers
(KI-057, KI-066, KI-095); optionally a server to host it (a paid choice, DEPLOYMENT.md).

**Backend Phase 20: Production Deployment and Final Audit**: complete (2026-12-23). **All 20
backend phases are built.** Report:
[phase-reports/BACKEND_PHASE_20_REPORT.md](phase-reports/BACKEND_PHASE_20_REPORT.md); deployment:
[DEPLOYMENT.md](DEPLOYMENT.md); review: [FINAL_AUDIT.md](FINAL_AUDIT.md).
**Frontend Phase 6 (Production)**: complete (2026-12-23). **The frontend is complete.** Report:
[phase-reports/FRONTEND_PHASE_6_REPORT.md](phase-reports/FRONTEND_PHASE_6_REPORT.md); plan:
[FRONTEND_ROADMAP.md](FRONTEND_ROADMAP.md). `main` requires eight CI checks before merging. **Next: nothing planned; see "Left for the owner" above.** Waiting for
the user: the Anthropic API key (KI-057) and, optionally, a hosting choice (a paid decision). Still open from Phases
12 to 14: the first real answers and the judged metrics wait for the user's Anthropic API key
(KNOWN_ISSUES KI-057, KI-066).

**Working mode since 2026-12-20:** the user told Claude to complete every phase itself
("COMPLETE ALL PHASES BY YOUR OWN … COMPLETE EVERY MINUTE STEP OF THE PROJECT BY YOUR
SELF"). Claude writes the code, runs the tests, writes the docs, commits and pushes each
phase, and moves on without waiting for the approval phrase. The user is still asked for
anything only they may do: API keys, passwords, paid accounts, payments and choices that
cost money (an LLM provider in Phase 12, hosting in Phase 20).

The project follows the backend track in [BACKEND_ROADMAP.md](BACKEND_ROADMAP.md)
(20 backend phases). Phase 0 of the original [ROADMAP.md](ROADMAP.md) (environment setup) is
complete; the frontend and the remaining concept lessons follow after the backend
(TECHNICAL_DECISIONS TD-013).

| Phase | Status |
|---|---|
| Phase 0: Environment setup | Complete |
| Backend Phase 1: Architecture and Foundation | Complete (approved 2026-12-05) |
| Backend Phase 2: Database Architecture and Persistence | Complete (approved 2026-12-07) |
| Backend Phase 3: Authentication and Authorization | Complete (approved 2026-12-07) |
| Backend Phase 4: Document Management API | Complete (approved 2026-12-08) |
| Backend Phase 5: Document Ingestion Pipeline | Complete (approved 2026-12-08) |
| Backend Phase 6: Intelligent Chunking Engine | Complete (2026-12-20) |
| Backend Phase 7: Embedding Engine and Vector Storage | Complete (2026-12-20, built by Claude) |
| Backend Phase 8: Dense Retrieval Engine | Complete (2026-12-20, built by Claude) |
| Backend Phase 9: Sparse Retrieval Engine | Complete (2026-12-20, built by Claude) |
| Backend Phase 10: Hybrid Retrieval and RRF | Complete (2026-12-20, built by Claude) |
| Backend Phase 11: Cross-Encoder Reranking | Complete (2026-12-21, built by Claude) |
| Backend Phase 12: Context Assembly and LLM Integration | Built (2026-12-21, by Claude); real-model check pending (API key) |
| Backend Phase 13: Citation and Abstention Engine | Complete (2026-12-22, built by Claude); check on real answers pending (API key) |
| Backend Phase 14: Evaluation Backend | Complete (2026-12-22, built by Claude); judged metrics pending (API key) |
| Backend Phase 15: Background Processing and Job Management | Complete (2026-12-22, built by Claude) |
| Backend Phase 16: Caching and Performance Engineering | Complete (2026-12-22, built by Claude) |
| Backend Phase 17: Observability and Monitoring | Complete (2026-12-22, built by Claude) |
| Backend Phase 18: Security and Reliability Testing | Complete (2026-12-23, built by Claude) |
| Backend Phase 19: API Testing and Automated Quality Gates | Complete (2026-12-23, built by Claude); `main` protected by six required checks |
| Backend Phase 20: Production Deployment and Final Audit | Complete (2026-12-23, built by Claude) |

## Backend Phase 20 checklist

Built 2026-12-23 by Claude. Decision: TECHNICAL_DECISIONS TD-092.

- [x] Production image: exact lock file, models inside with pinned checksums, non-root
- [x] Production Compose stack: internal data network, hardened containers, migrations first
- [x] Environment separation and a production settings check; secrets generated, never printed
- [x] Least-privilege database role; database TLS settings; HSTS; job time limit
- [x] Health checks on every service; JSON logs rotated; monitoring profile
- [x] Backup and restore scripts, restore drill passed; rollback drill passed
- [x] Smoke test (13 checks) passed, and runs in CI
- [x] Deployment guide and final architecture and security review
- [x] **509 tests passed** locally

## Backend Phase 19 checklist

Built 2026-12-23 by Claude. Decision: TECHNICAL_DECISIONS TD-091.

- [x] CI workflow: lint, unit, integration (pgvector, two groups), coverage ≥ 88%, dependency audit
- [x] Evaluation gate with a committed baseline; proven to fail with reranking off
- [x] API contract snapshot; end-to-end journey test; coverage measured (91%)
- [x] 3 new tests; **476 passed** locally
- [x] Pull request #1 with CI on GitHub
- [x] Branch protection on `main` requiring the six checks (approved by the user)

## Backend Phase 18 checklist

Started 2026-12-22, finished 2026-12-23, built by Claude. Decision: TECHNICAL_DECISIONS TD-090.

- [x] Every master-instruction scenario traced through the code and tested
- [x] Audit tests generated from the OpenAPI routes (tokens, roles, documents, input)
- [x] Fixes: database timeouts (F1), answer deadline (F2), IDs on 500s (F3), headers (F4), JSON jobs (F5)
- [x] `pip-audit` (Pillow finding, not reachable), Ruff security rules, SQL review
- [x] Live: PostgreSQL restarted and stopped under requests
- [x] 21 new tests; **473 passed**; Ruff clean
- [x] Code committed (`6c184aa`); the security and reliability report; documentation

## Backend Phase 17 checklist

Started and finished 2026-12-22, built by Claude. Decision: TECHNICAL_DECISIONS TD-089.

- [x] OpenTelemetry SDK and instrumentations (compiled parts load under Smart App Control)
- [x] Spans for every step, GenAI conventions on the model call, jobs in the upload's trace
- [x] Metrics at /metrics and pushed to Prometheus; health monitor; trace IDs in logs
- [x] Jaeger, Prometheus (8 alert rules), Grafana (27-panel dashboard) in a Compose profile
- [x] 9 new tests; **452 passed**; Ruff clean
- [x] Live check: traces across API and worker, metrics, alerts, dashboard; overhead measured
- [x] Code committed (`e859b21`); documentation and the Phase 17 report

## Backend Phase 16 checklist

Started and finished 2026-12-22, built by Claude. Decisions: TECHNICAL_DECISIONS TD-087, TD-088.

- [x] Baseline load test (EXP-L-1), run twice; the quieter run reported
- [x] Caches: question vectors, search results (document fingerprint), answers; breaker
- [x] Rate limits, storage quota, daily spending limit; password hashing off the event loop
- [x] Query plans of the search queries: no index needed at this size
- [x] 18 new tests; **443 passed**; Ruff clean; pytest in importlib mode
- [x] After load test with an emptied cache: uncached unchanged, cached 25× faster, answers free
- [x] Code committed (`809828f`, `c45ad6e`); documentation and the Phase 16 report

## Backend Phase 15 checklist

Started and finished 2026-12-22, built by Claude. Decision: TECHNICAL_DECISIONS TD-086.

- [x] Celery 5.7 and redis 8.2 (pure Python: no Smart App Control issue); Redis 7 in Docker
      with a password and the append-only file (port 6379; another local project uses 6380)
- [x] Two jobs per version; claim, heartbeat, retries, dead letters, takeover, sweep
- [x] Evaluation runs in the worker; administrator job endpoints; `queue` readiness check
- [x] Migration `da1f4036589e`; upgrade, downgrade, upgrade; `alembic check` clean
- [x] Hourly clean-up of expired refresh tokens and unused files (KI-018, KI-021)
- [x] 20 new tests (one with a real Celery worker); **425 passed**; Ruff clean
- [x] Live check: worker killed mid-job and taken over; Redis stopped and recovered
- [x] Code committed (`3b246d7`, `0db64b2`); documentation and the Phase 15 report

## Backend Phase 14 checklist

Started and finished 2026-12-22, built by Claude. Decision: TECHNICAL_DECISIONS TD-085.

- [x] Design: Ragas's definitions without the library (57 extra packages); evidence-based
      context recall; Claude as judge with structured output (docs read)
- [x] `AnswerEngine` shared by chat and evaluation; chat tests unchanged (51 passed)
- [x] Datasets, runs, results, comparisons, judge, spending limit, management command
- [x] Migration `0049f1c5171d`; upgrade, downgrade, upgrade; `alembic check` clean
- [x] 32 new tests; **405 passed**; Ruff clean
- [x] EXP-K-1 through the live API: reproduces Experiments B, C and J; reranking's MRR gain is
      within noise, its top-3 gain is not
- [x] Code committed (`860c5d1`); documentation and the Phase 14 report
- [ ] With the API key: judged metrics on real answers, judging cost (KI-066)

## Backend Phase 13 checklist

Started 2026-12-21, finished 2026-12-22, built by Claude. Decision: TECHNICAL_DECISIONS TD-084.

- [x] 30 unanswerable questions; EXP-J-1: cut-offs, held-out check, conflict check
- [x] Evidence check, abstention before and after the model, conflicts, dates, passages
- [x] Migration `9c12ae2e48ac`; upgrade, downgrade, upgrade; `alembic check` clean
- [x] 31 new tests; **373 passed**; Ruff clean
- [x] Live check with the stand-in model; code committed (`e90a2cf`)
- [x] Documentation and the Phase 13 report
- [ ] With the API key: how often Claude answers the unanswerable questions that pass the check

## Backend Phase 12 checklist

Started and built 2026-12-21 by Claude. Decision: TECHNICAL_DECISIONS TD-083. LLM provider:
Claude, chosen by the user on 2026-12-21.

- [x] Claude API guidance and Citations API docs read; design: one citable document per chunk,
      citations checked again, no structured output (incompatible with citations)
- [x] `anthropic` 2.23.0 added; its compiled part run under Smart App Control first
- [x] `app/generation/` (context, prompts, providers, answer, cost), `ChatService`,
      chat repositories and schemas, `POST /chat` (JSON and SSE), conversation endpoints,
      settings, `.env.example`
- [x] Migration `2b4cc2151ef0`; upgrade, downgrade, upgrade; `alembic check` clean
- [x] 20 new tests; **342 passed**; Ruff clean
- [x] Live check with the stand-in model; live check of the no-credentials path (503, nothing
      sent); code committed and pushed (`12b1221`)
- [x] `backend/scripts/set_anthropic_key.ps1` (hidden prompt)
- [x] Documentation and the Phase 12 report
- [ ] **The user's step:** create an API key in the Claude Console (with credits) and save it
      with `scripts/set_anthropic_key.ps1` (attempts on 2026-12-21 did not reach the file)
- [ ] First real answers: quality, latency, tokens, cost per answer (KI-057)
- [ ] Experiment I (context budgets), within a budget the user approves

## Backend Phase 11 checklist

Started 2026-12-20, finished 2026-12-21, built by Claude. Decision: TECHNICAL_DECISIONS
TD-082.

- [x] Cross-encoders available locally through fastembed (no new dependency); speed probed;
      int8 ONNX files registered (`QUANTIZED_MODELS`)
- [x] Experiments C and H (EXP-C-1 / EXP-H-1): 7 models × 10/20/30/40 candidates on both
      question sets; bge-reranker-v2-m3 run stopped unfinished (too slow on this CPU)
- [x] `rerank.py` (`CrossEncoderReranker`, `WordOverlapReranker`, `create_reranker`),
      `pipeline.py` (`RerankedRetriever`), `POST /search/retrieve`, settings, `.env.example`,
      `RerankerDep`
- [x] 13 new tests; **322 passed**; Ruff clean; no migration needed
- [x] End-to-end run (retrieve against hybrid) and live check with the real model
- [x] Documentation and the Phase 11 report
- [x] Code and documentation committed and pushed (secret scan clean)
- [ ] The user's clean-up: unused experiment models in `backend/.models/` (~2.5 GB, KI-055)

## Backend Phase 10 checklist

Started and finished 2026-12-20, built by Claude. Decision: TECHNICAL_DECISIONS TD-081.

- [x] `app/retrieval/fusion.py` (RRF, weighted min-max, duplicates, deterministic ties)
- [x] Experiment G (EXP-G-1): 23 fusion variants on the live API's rankings
- [x] `HybridRetriever` (concurrent, one session each, weight 0 skips), `SessionFactoryDep`,
      `POST /search/hybrid`, `HybridSearchRequest` / `FusionRequest`, settings,
      `.env.example`; evaluation helper `uploaded_corpus`
- [x] 14 new tests; **309 passed**; Ruff clean; no migration needed
- [x] Experiment B (EXP-B-1) end to end, twice; step timings from the server log
- [x] Live check on port 8001 with the real model; throwaway accounts removed
- [x] Documentation and the Phase 10 report
- [x] Code and documentation committed and pushed (secret scan clean)

## Backend Phase 9 checklist

Started and finished 2026-12-20, built by Claude. Decisions: TECHNICAL_DECISIONS TD-079 and
TD-080.

- [x] Text-search options checked: no BM25 extension in the database image; parser
      behaviour on codes and identifiers probed
- [x] Keyword question set `knowrix_keywords_v1.json` (25 questions, 35 passages, pinned)
- [x] Experiment A part 1 (EXP-A-1): 10 designs on both question sets; BM25 query fixed
      from 150–1500 ms to 7–12 ms (`MATERIALIZED`)
- [x] Migration `1e74b5a864ca` (functions, generated column, GIN index); upgrade, downgrade,
      upgrade; `alembic check` clean
- [x] `search_scope.py` (shared visibility rule), `TextSearchRepository`, `SparseRetriever`,
      `retriever` in `POST /search`, BM25 settings, `.env.example`
- [x] 16 new tests; **295 passed**; Ruff clean
- [x] Experiment A part 2 (EXP-A-2) on the live server; scaling measured (KI-048);
      `ts_filter` speed-up (identical results)
- [x] Live check on port 8001; throwaway accounts removed
- [x] Documentation and the Phase 9 report
- [x] Code and documentation committed and pushed (secret scan clean)

## Backend Phase 8 checklist

Started and finished 2026-12-20, built by Claude. Decisions: TECHNICAL_DECISIONS TD-075 to
TD-078.

- [x] `app/retrieval/`: `base` (filters, `RetrievedChunk`), `dense` (`DenseRetriever`),
      `metrics`, `evaluation`
- [x] `POST /api/v1/search` (`SearchService`, schemas); settings `KNOWRIX_SEARCH_*` and
      `KNOWRIX_EMBEDDING_QUERY_PREFIX`; `.env.example`
- [x] Question set `knowrix_docs_v1.json` (45 questions, 73 passages, pinned to `f0aabfe`)
- [x] Experiment E part 2 (EXP-E-2) and D part 2 (EXP-D-2); defaults unchanged
- [x] End-to-end evaluation of the service: found the connection-pool exhaustion; fixed
      (TD-078) with a regression test; rerun clean, metrics identical to exact search
- [x] Live check on port 8001 with the real model; throwaway accounts removed
- [x] 30 new tests; **279 passed**; Ruff clean; no migration needed
- [x] Documentation and the Phase 8 report
- [x] Code and documentation committed and pushed (secret scan clean)

## Backend Phase 7 checklist

Started and finished 2026-12-20, built by Claude. Decisions: TECHNICAL_DECISIONS TD-070 to
TD-074.

- [x] Runtime tested in throwaway environments: PyTorch blocked by Smart App Control (twice);
      fastembed / ONNX Runtime loads (TD-070)
- [x] `fastembed` added; `.models/` ignored by Git; bge-small downloaded (65 MB)
- [x] `app/embeddings/`: `base`, `validation`, `hashing`, `fastembed_model`, `factory`,
      `indexing`, `backfill`
- [x] `EmbeddingRepository` and `nearest_query`; settings `KNOWRIX_EMBEDDING_*`;
      `.env.example`
- [x] Embedding in the ingestion job; `embedding_failed`; semantic chunking with the real
      model; `GET /documents/{id}/embeddings`
- [x] Migration `72fe9ed984fc` (HNSW index for bge-small, model index); Alembic ignores
      `ix_embeddings_hnsw_*`; applied to the development database, downgraded and applied
      again; `alembic check` clean
- [x] 28 new tests; **249 passed**; Ruff clean
- [x] Experiment E part 1 (EXP-E-1); vector index benchmark (HNSW / IVFFlat / exact)
- [x] Live check on port 8001 with the real model; backfill command run
- [x] Code committed and pushed (`c5b29ba`, 29 files; secret scan clean)
- [x] Documentation and the Phase 7 report
- [x] Documentation committed and pushed (secret scan clean)

## Backend Phase 6 checklist

Started 2026-12-08, after the Phase 5 approval. The whole phase was drafted and tested on a
throwaway copy first (221 tests passed), then written by the user one file at a time and
compared with the drafts. Decisions: TECHNICAL_DECISIONS TD-060 to TD-068.

- [x] User's decisions (2026-12-08): semantic chunking now against an embedder interface
      (TD-065); approximate token counting now, exact in Phase 7 (TD-063); defaults
      recursive, 512 tokens, 64 overlap, metadata-aware, provisional until Phase 8 (TD-066)
- [x] 6.1–6.7 `app/chunking/`: `__init__`, `tokens`, `sentences`, `embeddings`, `config`,
      `engine`, `metrics` (no new dependencies)
- [x] 6.8 `tests/test_chunking.py`: 44 passed (user's run, 2026-12-09)
- [x] 6.9–6.10 Settings `KNOWRIX_CHUNKING_*` / `KNOWRIX_CHUNK_*`; `.env.example`
- [x] 6.11–6.15 `ChunkRepository`, `IngestionRunner` (chunks in the ingestion job),
      `DocumentService` (`get_chunks`, `preview_chunks`, `_ready_version`), schemas, endpoints
- [x] 6.16–6.18 Tests: `test_ingestion.py` (audit `chunks`), `test_database.py` (count
      limited to its own user), new `test_chunks.py` (11 end-to-end)
- [x] 6.19 `experiments/chunking_comparison.py`; Experiment D part 1 (EXP-D-1), also run by
      the user
- [x] All 36 files identical to the drafts; Ruff clean; **221 passed** (user's run,
      2026-12-20); `alembic check` clean (no migration needed)
- [x] Live check on port 8001 (chunks, preview, 422, 404, 401, delete)
- [x] Code committed and pushed (`655810c`, 22 files; secret scan clean)
- [x] Documentation and the Phase 6 report
- [x] Documentation committed and pushed (`e0405c1`, 14 files; secret scan clean)
- [x] Project moved to `D:\dev\knowrix`, with uv's cache and Docker's disk on D:
      (2026-12-20, TD-069); **221 passed** again from D: (user's run)
- [x] Gate: superseded by the user's instruction of 2026-12-20 to carry on through the
      phases

## Backend Phase 5 checklist

Started 2026-12-08, after the Phase 4 approval. The whole phase was drafted and tested on a
throwaway copy first (166 tests passed), then written by the user one file at a time and
compared with the drafts. Decisions: TECHNICAL_DECISIONS TD-049 to TD-059.

- [x] 5.1 Libraries: pdfplumber 0.11.11, python-docx 1.2.0, beautifulsoup4 4.15.0 (compiled
      parts imported and run under Smart App Control in a throwaway environment first)
- [x] OCR decision (user, 2026-12-08): detect scanned pages now, OCR later (TD-054)
- [x] 5.2–5.5 Models: `document_blocks`, `text_hash`, `extracted_metadata`; migration
      `5ae1e4bc35c6` generated by the user, compared with the draft, applied
- [x] 5.6–5.7 Setting `KNOWRIX_INGESTION_MAX_PAGES`; `.env.example`
- [x] 5.8–5.15 `app/ingestion/`: results, cleaning, PDF, Word, HTML, text / Markdown,
      pipeline
- [x] 5.16–5.22 Storage `load`, repositories, `IngestionRunner`, document service, schemas,
      endpoints (`/process`, `/content`), startup recovery in `main.py`
- [x] 5.23–5.27 Tests: `pdf_factory`, cleaning, parsers, end-to-end ingestion, updated
      document tests
- [x] 5.28–5.29 Ruff clean; **166 tests pass**
- [x] Manual check on the live server (uploads in every outcome, content, paging, process
      again, 404 for other users, audit events); check documents deleted afterwards
- [x] Code committed and pushed (`478cda7`, 31 files)
- [x] Phase 5 documentation and completion report
- [x] Documentation committed and pushed (`91fafcd`)
- [x] Approval: "PHASE COMPLETED — START NEXT PHASE" (2026-12-08)

## Backend Phase 4 checklist

Started 2026-12-07, after the Phase 3 approval. The whole phase was drafted and tested on a
throwaway copy first (100 tests passed), then written by the user one file at a time and
compared with the drafts. Decisions: TECHNICAL_DECISIONS TD-041 to TD-048.

- [x] 4.1 Library: `python-multipart` 0.0.34 (pure Python, imported in a throwaway
      environment first)
- [x] 4.2 Settings: `KNOWRIX_UPLOAD_DIR`, `KNOWRIX_MAX_UPLOAD_BYTES`; `.env.example`
- [x] 4.3 Errors (413, 415, 422 `invalid_file`), file checks (`files.py`), storage
      (`storage.py`)
- [x] 4.4 Size limit middleware; storage attached in `create_app`; `SettingsDep` reads the
      app's own settings (bug found by the draft tests)
- [x] 4.5 Repositories: documents and versions, limited by owner; audit target
- [x] 4.6 Schemas, 4.7 `DocumentService`, 4.8 six endpoints under `/api/v1/documents`
- [x] 4.9 Tests: 100 passed (59 without the database); Ruff clean; no migration needed
- [x] Manual check in `/docs`: a `.txt` upload 201 (checked in the database and on disk); a
      picture refused with 415
- [x] Code committed and pushed (`15dbd56`, 19 files)
- [x] Phase 4 documentation and completion report
- [x] Documentation committed and pushed (`0e13920`)
- [x] Approval: "PHASE COMPLETED — START NEXT PHASE" (2026-12-08)

## Backend Phase 3 checklist

Started 2026-12-07, after the Phase 2 approval. The whole phase was drafted and tested on a
throwaway copy first (54 tests passed), then written by the user one file at a time and
compared by hash with the drafts.

### Libraries and configuration

- [x] argon2-cffi 25.1.0, PyJWT 2.15.1, email-validator 2.4.0 (tested first against Smart App
      Control in a throwaway environment)
- [x] JWT settings and `.env.example` entries; a 64-character secret generated into
      `backend/.env` (checked by length only); the app refuses to start without it

### Code

- [x] Security helpers (`app/core/security.py`); 401 responses send `WWW-Authenticate: Bearer`
- [x] `refresh_tokens` table and roles `user` / `administrator` (migration `839f67df9b62`,
      applied; `alembic check` clean)
- [x] Repositories: refresh tokens, audit events, user with role
- [x] Schemas, `AuthService`, guards (`CurrentUser`, `require_role`)
- [x] Endpoints under `/api/v1/auth`: register, login, refresh, logout, me

### Quality

- [x] 54 tests pass (30 without the database); Ruff lint and format clean
- [x] Manual check in `/docs`: register and login worked; audit events and a hashed refresh
      token appeared in the development database
- [x] Code committed and pushed (`a9956a1`, 23 files)

### Documentation and gate

- [x] Phase 3 documentation and completion report
- [x] Documentation committed and pushed (`0802c63`)
- [x] Approval: "PHASE COMPLETED — START NEXT PHASE" (2026-12-07)

## Running the backend

Start **Docker Desktop** first. Then:

| Task | Folder | Command |
|---|---|---|
| Start PostgreSQL and Redis | `D:\dev\knowrix` | `docker compose up -d` |
| Start monitoring (optional) | `D:\dev\knowrix` | `docker compose --profile observability up -d` (Grafana http://127.0.0.1:3000, Jaeger :16686, Prometheus :9090) |
| Apply migrations | `D:\dev\knowrix\backend` | `uv run python -m alembic upgrade head` |
| Start the server | `D:\dev\knowrix\backend` | `uv run python -m uvicorn app.main:app --reload --port 8001` |
| Start the worker (processes documents) | `D:\dev\knowrix\backend` | `uv run python -m celery -A app.worker worker --pool threads --concurrency 2 --queues ingestion,embedding,evaluation --loglevel INFO` |
| Run the tests | `D:\dev\knowrix\backend` | `uv run python -m pytest -v` (CI runs them on GitHub for every push and pull request) |
| Lint | `D:\dev\knowrix\backend` | `uv run ruff check .` |
| Format | `D:\dev\knowrix\backend` | `uv run ruff format .` |
| Git | `D:\dev\knowrix` | `git status`, `git add`, `git commit`, `git push` |

- Use `python -m` for uvicorn, pytest and alembic: their `.exe` launchers are blocked by Smart
  App Control (KNOWN_ISSUES KI-005).
- Port 8001 because another local project uses 8000 (KI-012).
- Without `--reload`, add `--loop asyncio:SelectorEventLoop` (KI-011).
- `backend/.env` must contain `KNOWRIX_JWT_SECRET_KEY` (at least 32 characters), or the app
  will not start (TD-037).
- Uploaded files go to `backend/uploads/` (ignored by Git). In `/docs`, log in, then paste the
  `access_token` into **Authorize** (only the token: no quotes, no `Bearer`) before calling
  document endpoints; tokens last 15 minutes.
- Since Phase 5 every upload is read in the background: check `/status`, then `/content`;
  since Phase 6 also `/chunks` (and `/chunks/preview` to try other settings); since
  Phase 7 `/embeddings`. The first document after a server start loads the embedding model
  (under a second; the very first time it is downloaded into `backend/.models`).
  Since Phase 15 the **worker** processes documents and evaluation runs: without it uploads
  stay `uploaded` (queued in Redis) until it starts. Restarting the server stops nothing; a
  worker that stops has its jobs taken over by the next one. For a quick try without a worker,
  set `KNOWRIX_TASK_BACKEND=inline` (jobs run inside the server, no retries).

## Development environment

Verified 2026-11-30; backend Python re-verified 2026-12-05; disk re-checked 2026-12-07.

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 10.0.26300 |
| CPU | AMD Ryzen 7 7445HS (6 cores / 12 threads) |
| RAM | 15.2 GB usable |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB, driver 610.91; AMD Radeon 740M (integrated) |
| Free disk | C: 28 GB, D: 93 GB, E: 99.9 GB (2026-12-20, after the move to D:; see KNOWN_ISSUES KI-001) |
| Project folder | `D:\dev\knowrix` (moved from `C:\dev\knowrix` on 2026-12-20, TD-069) |
| uv cache | `D:\uv-cache` (user environment variable `UV_CACHE_DIR`) |
| Shell | PowerShell 7.7.0 (Windows Terminal default profile) |
| Git | 2.56.1.windows.1 |
| Backend Python | 3.12.10 (python.org build, pinned via `.python-version`; reinstalled with winget on 2026-12-20 after it had been uninstalled, KNOWN_ISSUES KI-002) |
| uv | 0.13.5 |
| GitHub CLI | 2.106.0 |
| Docker | Docker Desktop 4.101.0, client 29.9.2, Compose v5.6.0, on WSL 2; disk image in `D:\DockerDesktop\DockerDesktopWSL` (moved 2026-12-20) |
| PostgreSQL | 18.7 with pgvector 0.8.7 (container `knowrix-postgres`) |
| VS Code | 1.143.0 |
| Node.js | v26.13.1 (needed for the frontend) |

## Resume point

**Backend Phase 18 is complete (2026-12-23).** Code `6c184aa` and the documentation are
committed and pushed. **Next: Phase 19 (API Testing and Automated Quality Gates)**, built by
Claude (BACKEND_ROADMAP "Phase 19 preview"); it may need the user to enable GitHub Actions or
branch protection on GitHub. Monitoring: `docker compose --profile observability up -d`,
then start the API and worker with `KNOWRIX_TRACING_EXPORTER=otlp` and
`KNOWRIX_METRICS_OTLP_ENDPOINT=http://127.0.0.1:9090/api/v1/otlp/v1/metrics`; Grafana's user is
`admin`, its password `GRAFANA_ADMIN_PASSWORD` in the root `.env` (generated by Claude, never
shown). The monitoring containers were stopped after the check to free memory. Caching and rate limits use the same
Redis as the job queue; with `KNOWRIX_CACHE_BACKEND=memory` the server runs without Redis
(rate limits then count in memory). Docker now runs two containers, `knowrix-postgres`
and `knowrix-redis` (Redis's password is in both `.env` files, generated by Claude, never
shown).

**Waiting for the user:** the Anthropic API key, saved with
`pwsh -NoProfile -File D:\dev\knowrix\backend\scripts\set_anthropic_key.ps1` in a terminal
(hidden prompt; never in chat). Then: one real answer and its cost, a budget the user approves,
Experiment I, and a judged evaluation run (KI-057, KI-066). Clean-ups only the user should do:
delete `D:\p7-sandbox` and `D:\p7-onnx` (KI-045), the unused model folders in
`backend/.models` (keep `models--Qdrant--bge-small-en-v1.5-onnx-Q` and
`models--Xenova--ms-marco-MiniLM-L-6-v2`), and the old `C:\dev\knowrix` and
`C:\dev\rag-platform` (KI-006, TD-069).

**The project lives in `D:\dev\knowrix`** (TD-069): uv's cache is `D:\uv-cache`, Docker's disk
is in `D:\DockerDesktop`, the models are in `backend/.models`. After a restart, start Docker
Desktop, then `docker compose up -d --wait` in `D:\dev\knowrix`.

**The development database** holds the Phase 4 test document (owned by the made-up account
`tester2@example.com`, KI-028), the golden dataset `knowrix-docs-golden` v1 and the six EXP-K-1
runs with their 600 results (their throwaway account was deleted; `created_by_id` is empty).
Making an administrator: `uv run python -m app.admin grant <email>`. The throwaway database
`knowrix_scratch` is kept at the user's request.

`.vscode/settings.json` has an uncommitted change made by VS Code itself
(`"python.terminal.useEnvFile": true`); it is deliberately left out of commits.
