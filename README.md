# Nexora

**Answers you can check.** Nexora answers questions from your own documents and shows, beside
every statement, the passage it came from, with the quoted words highlighted. When your
documents do not say, it tells you instead of guessing.

![The public home page: an example answer with its highlighted source passages](docs/images/home-public.png)

[Live showcase](https://karthikeya0407.github.io/nexora/) ·
[CI](https://github.com/karthikeya0407/nexora/actions/workflows/ci.yml) ·
[Engineering report](docs/ENGINEERING_REPORT.md) ·
[Deployment guide](docs/DEPLOYMENT.md) ·
[Security review](docs/FINAL_AUDIT.md)

Nexora was called **Knowrix** until December 2026. Settings, databases and containers still use
`knowrix` names (TD-095).

## What it does

- **Reads your documents**: PDF, Word, Markdown, HTML and plain text, with pages and sections
  remembered, versions kept, and duplicates noticed.
- **Finds the evidence** with hybrid retrieval: semantic search (pgvector) and keyword search
  (BM25 in PostgreSQL) fused with Reciprocal Rank Fusion, then reranked by a cross-encoder.
- **Answers with citations** written by Claude from the passages alone; every citation is checked
  against the passage before it is shown, and statements without one are withheld.
- **Says "not found"** when the evidence is too weak, from a rule calibrated on held-out questions.
- **Measures itself**: a versioned benchmark, an evaluation backend that tells real improvements
  from noise, and a CI gate that fails any change that makes retrieval clearly worse.

| Ask: "not found" drawn as an absence, with the reason | Search: four ways of searching, side by side |
|---|---|
| ![Ask page with a question the documents do not answer](docs/images/ask-not-found.png) | ![Search comparing best match and meaning, the same passage outlined in both](docs/images/search-compare.png) |
| **A document**: the text as Nexora read it, in the documents' own serif | **Home**: ask straight away, recent conversations, document status |
| ![Document page with headings and passages](docs/images/document.png) | ![Signed-in home page](docs/images/home-signed-in.png) |

## Results

Measured on a 100-question benchmark (70 answerable with located evidence, 30 not answerable by
the documents) over the project's own documentation; every figure is in the
[experiment log](docs/EXPERIMENT_LOG.md).

| Retrieval (70 answerable questions) | Recall@5 | Recall@10 | MRR |
|---|---|---|---|
| Semantic search alone | 0.605 | 0.800 | 0.571 |
| Keyword search alone (BM25) | 0.686 | 0.779 | 0.586 |
| Hybrid (RRF) | 0.721 | 0.888 | 0.629 |
| **Hybrid + reranking (what answers use)** | **0.786** | **0.888** | **0.667** |

- **Abstention** (held-out): withholds 83% of unanswerable questions, wrongly withholds 6% of
  answerable ones.
- **Speed** (laptop CPU, production stack): searches 25 to 33 ms, reranked 328 ms, repeated
  searches about 12 ms from the cache; zero errors under load.
- **Not yet measured:** the real model's answers (faithfulness, citation correctness), which need
  an Anthropic API key. See [Limitations](docs/ENGINEERING_REPORT.md#7-limitations).

## How it is built

```
browser ─► nginx (React app, /api) ─► FastAPI ─► PostgreSQL + pgvector
                                         │  └──► local models (embeddings, reranker), Claude
                                         └─► Redis ─► Celery worker (read, chunk, embed, evaluate)
```

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, async SQLAlchemy 2.0, psycopg 3, Alembic |
| Data | PostgreSQL 18, pgvector (HNSW), full-text search with BM25, Redis |
| Models | BAAI/bge-small-en-v1.5 and MiniLM-L-6 (int8) on ONNX Runtime; Claude through the Anthropic SDK |
| Jobs | Celery workers, job state in PostgreSQL (retries, leases, dead letters) |
| Frontend | React 19, TypeScript, Tailwind CSS 4, TanStack Query, React Router |
| Operations | Docker Compose, nginx, OpenTelemetry, Prometheus, Grafana, GitHub Actions |
| Quality | Pytest, Vitest, Testing Library, Playwright, axe, Ruff, ESLint |

**Engineering:**
- **Tests:** 569 automated (91% backend coverage).
- **Merge gate:** eight required checks before anything reaches `main`, including a real-browser journey with an accessibility scan.
- **Security:** an OWASP-based review, a least-privilege database role, and hardened containers.
- **Operations:** checked backups, with restore and rollback both tested.
- **Decisions:** 94 recorded, each with its alternatives.

The [engineering report](docs/ENGINEERING_REPORT.md) tells the whole story, including what went
wrong.

## Run it

### Production (one server, Docker)

```
python3 deploy/make_env.py          # .env.production with new random secrets (never printed)
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build --wait
python3 deploy/smoke_test.py http://127.0.0.1:8080
```

Open http://localhost:8080. Put a TLS proxy in front on a server; backups, updates and rollback
are in the [deployment guide](docs/DEPLOYMENT.md). Answers need `PROD_ANTHROPIC_API_KEY` in
`.env.production`; everything else works without it.

### Development

Requirements: [uv](https://docs.astral.sh/uv/), Python 3.12, Node.js 22+, Docker. Commands are
PowerShell.

1. Database and job queue, from the repository root:

   ```powershell
   Copy-Item .env.example .env       # then set your own POSTGRES_PASSWORD and REDIS_PASSWORD
   docker compose up -d
   ```

2. Backend:

   ```powershell
   cd backend
   Copy-Item .env.example .env       # set KNOWRIX_DATABASE_PASSWORD and KNOWRIX_REDIS_PASSWORD to the same values
   # A random secret for signing tokens (never share it):
   $key = [System.Security.Cryptography.RandomNumberGenerator]::GetHexString(64, $true)
   (Get-Content .env) -replace '^KNOWRIX_JWT_SECRET_KEY=.*', "KNOWRIX_JWT_SECRET_KEY=$key" | Set-Content .env
   uv sync
   uv run python -m alembic upgrade head
   uv run python -m uvicorn app.main:app --reload --port 8001
   ```

   In a second terminal, the worker that reads documents:

   ```powershell
   uv run python -m celery -A app.worker worker --pool threads --concurrency 2 --queues ingestion,embedding,evaluation --loglevel INFO
   ```

   Without a worker, `KNOWRIX_TASK_BACKEND=inline` processes uploads inside the server. Without
   an Anthropic key, `KNOWRIX_LLM_PROVIDER=fake` gives a stand-in model; to use Claude, save a key
   with `pwsh -NoProfile -File scripts\set_anthropic_key.ps1` (hidden prompt, into the ignored
   `.env`). The models download into `backend/.models/` on first use. Interactive API docs:
   http://127.0.0.1:8001/docs. On Windows, `--reload` (or `--loop asyncio:SelectorEventLoop`)
   is needed for the database driver (KI-011).

3. Web app, in a third terminal:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

   Open http://localhost:5173; `/api` is forwarded to the backend on port 8001.

4. Checks:

   ```powershell
   cd backend; uv run python -m pytest; uv run ruff check .
   cd ../frontend; npm test; npm run lint; npm run typecheck
   ```

   The 193 backend integration tests need the database from step 1. The browser tests run
   against the production stack (`npx playwright test`, see `frontend/playwright.config.ts`).

## Documentation

| Document | Purpose |
|---|---|
| [ENGINEERING_REPORT](docs/ENGINEERING_REPORT.md) | The project end to end: decisions, results, lessons, limitations |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | Production: deployment, HTTPS, secrets, backups, updates, rollback |
| [FINAL_AUDIT](docs/FINAL_AUDIT.md) | Architecture and security review (OWASP API Top 10) |
| [EXPERIMENT_LOG](docs/EXPERIMENT_LOG.md) | Every experiment and the decision it led to |
| [EVALUATION_REPORT](docs/EVALUATION_REPORT.md) | The benchmark and evaluation results |
| [PERFORMANCE_REPORT](docs/PERFORMANCE_REPORT.md) | Latency, throughput and resources |
| [TECHNICAL_DECISIONS](docs/TECHNICAL_DECISIONS.md) | 94 decisions and the reasons behind them |
| [API_DOCUMENTATION](docs/API_DOCUMENTATION.md) | Endpoints and the error format |
| [BACKEND_ARCHITECTURE](docs/BACKEND_ARCHITECTURE.md) / [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md) | The backend and its tables |
| [FRONTEND_ROADMAP](docs/FRONTEND_ROADMAP.md) | The web app's phases and design system |
| [SECURITY](docs/SECURITY.md) / [SECURITY_RELIABILITY_REPORT](docs/SECURITY_RELIABILITY_REPORT.md) | Security controls; the failure-scenario audit |
| [TESTING_REPORT](docs/TESTING_REPORT.md) | Test results per phase |
| [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) | Limits, risks and technical debt |
| [PROJECT_STATUS](docs/PROJECT_STATUS.md) / [CHANGELOG](docs/CHANGELOG.md) | Where it stands; what changed |
