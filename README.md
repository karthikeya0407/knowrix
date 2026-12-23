# Knowrix

**Knowrix** is a production-oriented **Retrieval-Augmented Generation (RAG)** system: upload documents, ask
questions, and get answers that are grounded in those documents, with citations, and an honest
"I can't answer this reliably" when the evidence isn't there.

> **Status:** all 20 backend phases are built (Phase 20: Production Deployment and Final
> Audit): a tested
> FastAPI backend on PostgreSQL + pgvector with registration, login, roles, document upload
> and versioning with ownership checks, background reading of PDF, Word, HTML, Markdown and
> text files into clean text blocks that remember their page and section, chunking with four
> measured strategies, and a local embedding model (`BAAI/bge-small-en-v1.5`) whose versioned
> vectors are stored with an HNSW index, and search by meaning (dense), by words (sparse:
> BM25 over PostgreSQL full-text search) or both fused with Reciprocal Rank Fusion
> (`POST /api/v1/search/hybrid`), then reranked by a local cross-encoder
> (`POST /api/v1/search/retrieve`), measured on 70 evaluation questions: hybrid finds the most
> evidence (recall@10 0.89 against 0.80) and reranking puts it higher in the top 3 (recall@3
> +0.10); and answers
> with verified citations from Claude (`POST /api/v1/chat`, streaming available), tested with a
> stand-in model while the API key is pending. When the evidence is too weak Knowrix says so
> instead of answering: on held-out questions it stops 83% of unanswerable ones and wrongly
> stops 6% of answerable ones. An evaluation backend stores versioned question sets, runs them
> through the same code users get, keeps every question's result and tells real improvements
> from noise (`/api/v1/evaluation`). Documents and evaluation runs are processed by Celery
> workers through a Redis queue, with retries, dead letters and takeover of jobs whose worker
> stopped. Repeated searches and questions are served from a cache (reranked search: 470 ms →
> 20 ms; repeated answers cost nothing), with rate limits, a storage quota and a daily
> spending limit per user. Every request is traced with OpenTelemetry (each step, model tokens,
> background jobs), with metrics, alerts and a Grafana dashboard. A security and reliability
> audit (forged tokens, other users' data, injection, malicious uploads, dependency outages)
> passed after four fixes ([report](docs/SECURITY_RELIABILITY_REPORT.md)). GitHub Actions runs
> 509 tests (91% coverage), lint and a dependency audit on every change, and an evaluation gate
> when retrieval or generation changes. A production image and Docker Compose stack (hardened
> containers, a least-privilege database role, checked backups, tested restore and rollback) is
> ready for a server behind a TLS proxy ([deployment guide](docs/DEPLOYMENT.md),
> [final review](docs/FINAL_AUDIT.md)). The browser app (React, TypeScript, Tailwind) is complete:
> a public home page, sign-in, documents, Ask with every cited passage highlighted beside the
> answer, search, and evaluation and operations pages for administrators; it is served by nginx
> in the same stack, tested end to end in a real browser with an accessibility scan. See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## What it will do

- Ingest PDF, DOCX, TXT, Markdown and HTML documents (parsing, cleaning, deduplication, versioning)
- Split documents into chunks with configurable, experimentally compared strategies
- **Hybrid retrieval**: dense semantic search (pgvector) + sparse keyword search, fused with
  Reciprocal Rank Fusion
- **Cross-encoder reranking** of retrieved candidates
- Grounded answer generation through a provider-independent LLM layer, with source citations
  and abstention on insufficient evidence
- A versioned golden evaluation dataset with retrieval and generation metrics
- Observability (OpenTelemetry, Prometheus, Grafana), caching, background jobs, auth, CI/CD

Every major component is justified by a measured experiment. See
[docs/EXPERIMENT_LOG.md](docs/EXPERIMENT_LOG.md).

## Tech stack (planned)

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Data | PostgreSQL, pgvector, PostgreSQL full-text search, Redis |
| AI | Sentence Transformers (embeddings, cross-encoder), hosted LLM API |
| Jobs | Celery, Redis (built in Phase 15) |
| Frontend | React, TypeScript, Tailwind CSS |
| Observability | OpenTelemetry, Prometheus, Grafana |
| Tooling | uv, Ruff, Pytest, Docker Compose, GitHub Actions |

## Documentation

| Document | Purpose |
|---|---|
| [PROJECT_STATUS](docs/PROJECT_STATUS.md) | Current phase, completed and pending work |
| [BACKEND_ROADMAP](docs/BACKEND_ROADMAP.md) | The 20 backend phases and their status |
| [ROADMAP](docs/ROADMAP.md) | Overall project phases and experiments |
| [BACKEND_ARCHITECTURE](docs/BACKEND_ARCHITECTURE.md) | Backend design as built |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Target system design |
| [API_DOCUMENTATION](docs/API_DOCUMENTATION.md) | Endpoints and the error format |
| [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md) | Tables, constraints, delete rules, migrations |
| [SECURITY](docs/SECURITY.md) | Security controls, in place and planned |
| [TECHNICAL_DECISIONS](docs/TECHNICAL_DECISIONS.md) | Decisions and the reasons behind them |
| [TESTING_REPORT](docs/TESTING_REPORT.md) | Test results per phase |
| [PERFORMANCE_REPORT](docs/PERFORMANCE_REPORT.md) | Measured performance results |
| [CHANGELOG](docs/CHANGELOG.md) | History of changes |
| [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) | Bugs, risks and technical debt |
| [EXPERIMENT_LOG](docs/EXPERIMENT_LOG.md) | Experiments A–L and their results |
| [EVALUATION_REPORT](docs/EVALUATION_REPORT.md) | Benchmark and evaluation results |
| [SECURITY_RELIABILITY_REPORT](docs/SECURITY_RELIABILITY_REPORT.md) | Security and reliability audit (Phase 18) |

## Getting started (backend)

Requirements: [uv](https://docs.astral.sh/uv/), Python 3.12 and Docker. Commands below are
PowerShell.

1. Start the database and the job queue (from the repository root):

   ```powershell
   Copy-Item .env.example .env       # then set your own POSTGRES_PASSWORD and REDIS_PASSWORD
   docker compose up -d
   ```

2. Set up and start the backend:

   ```powershell
   cd backend
   Copy-Item .env.example .env       # set KNOWRIX_DATABASE_PASSWORD to the same password
   # Generate a random secret for signing tokens and add it to .env (never share it):
   $key = [System.Security.Cryptography.RandomNumberGenerator]::GetHexString(64, $true)
   (Get-Content .env) -replace '^KNOWRIX_JWT_SECRET_KEY=.*', "KNOWRIX_JWT_SECRET_KEY=$key" | Set-Content .env
   uv sync                           # install dependencies from uv.lock
   uv run python -m alembic upgrade head
   uv run python -m uvicorn app.main:app --reload
   ```

   In a second terminal, start the worker that processes documents (set
   `KNOWRIX_REDIS_PASSWORD` in `backend/.env` to the same value as `REDIS_PASSWORD`):

   ```powershell
   uv run python -m celery -A app.worker worker --pool threads --concurrency 2 --queues ingestion,embedding,evaluation --loglevel INFO
   ```

   Open http://127.0.0.1:8000/docs for the interactive API docs. If port 8000 is taken, add
   `--port 8001` and use that port instead. On Windows, `--reload` is needed for the database
   driver (or add `--loop asyncio:SelectorEventLoop`); see
   [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) KI-011.

   Uploaded files are saved in `backend/uploads/` (ignored by Git). To keep them elsewhere,
   set `KNOWRIX_UPLOAD_DIR` in `backend/.env`. Each upload is read in the background right
   after it is saved; follow it with `GET /api/v1/documents/{id}/status`, then read the text
   with `GET /api/v1/documents/{id}/content` and its chunks with
   `GET /api/v1/documents/{id}/chunks` (chunking settings: `KNOWRIX_CHUNK*` in
   `backend/.env.example`). Every chunk is embedded by a local model, downloaded from
   Hugging Face into `backend/.models/` on first use (67 MB, ignored by Git); see which model
   made a document's vectors with `GET /api/v1/documents/{id}/embeddings` (settings:
   `KNOWRIX_EMBEDDING_*`). Search your ready documents with `POST /api/v1/search`
   by meaning (default) or by words with `"retriever": "sparse"`, or both at once with
   `POST /api/v1/search/hybrid`, or reranked with `POST /api/v1/search/retrieve` (settings:
   `KNOWRIX_SEARCH_*`, `KNOWRIX_RERANK_*`; the reranking model, 110 MB, downloads into
   `backend/.models/` on first use). Ask questions with `POST /api/v1/chat`: answers come from
   Claude and need Anthropic credentials. Create an API key in the Claude Console
   (platform.claude.com, with credits under Billing) and save it with
   `pwsh -NoProfile -File scripts\set_anthropic_key.ps1` (hidden prompt; the key goes to the
   ignored `.env`). Without a key, set `KNOWRIX_LLM_PROVIDER=fake` for a stand-in model. Without the worker,
   uploads wait in the queue; `KNOWRIX_TASK_BACKEND=inline` runs them inside the server instead
   (no retries).

3. Start the browser app (Node.js 22 or newer), in a third terminal from the repository root:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

   Open http://localhost:5173. The app forwards `/api` to the backend on port 8001 (start it
   with `--port 8001`, or set `KNOWRIX_API_URL`). Frontend checks: `npm test`, `npm run lint`,
   `npm run typecheck`; after an API change, `npm run api:types`.

4. Run the backend tests and checks (the 192 integration tests need the database; without it
   they are skipped):

   ```powershell
   uv run python -m pytest -v
   uv run ruff check .
   ```
