# Technical Decisions

Each decision records what was chosen, what else was considered, and why. A decision is changed
only with a new entry that explains the reason and the migration impact.

## TD-001: Python 3.12, pinned per project

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Use Python 3.12, pinned with `.python-version` (`uv python pin 3.12`).
- **Alternatives:** Python 3.13; Python 3.15 (installed, and the `py` launcher's default).
- **Reason:** 3.12 has the widest, most stable support across PyTorch, sentence-transformers,
  Celery and Ragas. 3.15 was released weeks ago and ML libraries may not support it yet. Pinning
  makes the project independent of whichever Python a machine defaults to.
- **Consequence:** Always run project code with `uv run`, not bare `python` or `py`.

## TD-002: uv for Python, virtual environments and dependencies

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Use uv to manage the Python version, virtual environment and dependencies, with
  a lockfile.
- **Alternatives:** pip + venv + pip-tools; Poetry; Conda.
- **Reason:** One fast tool; the lockfile gives reproducible installs locally, in Docker and in CI.

## TD-003: Project location `C:\dev\knowrix`

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Keep the repository at a short path outside OneDrive-synced folders.
- **Reason:** Avoids Windows path-length errors (e.g. `node_modules`) and file locking or
  corruption caused by cloud sync.

## TD-004: LF line endings in the repository

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** `.gitattributes` stores text files with LF; `.ps1`, `.bat`, `.cmd` keep CRLF;
  binary formats are marked `binary`. VS Code saves new files with LF (`files.eol`).
- **Reason:** Code runs in Linux containers and Linux CI runners, where CRLF breaks shell scripts.
  Marking PDF/DOCX as binary prevents Git from corrupting test documents.

## TD-005: Default branch `main`

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** `git config --global init.defaultBranch main`.
- **Reason:** Matches GitHub's default and avoids `master`/`main` mismatches.

## TD-006: Private commit email

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Commits use the GitHub noreply address; GitHub email privacy and push protection
  are enabled.
- **Reason:** The repository will be public, and commit metadata is visible to anyone.

## TD-007: PowerShell 7 as the default shell

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Use PowerShell 7 (Windows Terminal default profile) instead of Windows
  PowerShell 5.1.
- **Reason:** UTF-8 by default (5.1 writes UTF-16 on redirection), `&&` / `||` operators, and a
  `RemoteSigned` execution policy that allows local scripts such as virtual environment activation.

## TD-008: Ruff for linting and formatting

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Ruff formats Python on save and organises imports. Maximum line length: 100.
- **Alternatives:** Black + isort + Flake8.
- **Reason:** One fast tool replacing several; widely adopted.

## TD-009: Infrastructure services run in Docker

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** PostgreSQL, Redis, Celery workers, Prometheus and Grafana run as containers via
  Docker Compose; none are installed natively.
- **Reason:** Reproducible across machines and identical to deployment. Celery does not officially
  support Windows, so its workers must run in Linux containers.

## TD-010: Single PostgreSQL database for relational, vector and keyword data (planned)

- **Date:** 2026-11-29 (Phase 0). To be confirmed in Phases 1 and 4.
- **Decision:** PostgreSQL with pgvector for vectors and built-in full-text search for keywords.
- **Alternatives:** A dedicated vector database (e.g. Qdrant, Weaviate) plus Elasticsearch/OpenSearch.
- **Reason:** Fewer moving parts; permission filtering happens in the same SQL query as retrieval.
- **Known trade-off:** PostgreSQL's `ts_rank` is not true BM25 (see KNOWN_ISSUES KI-004).

## TD-011: Concept lessons taught just-in-time

- **Date:** 2026-11-30 (Phase 0)
- **Decision:** Phase 0 lessons 3–7 (embeddings, vector databases, hybrid search and reranking,
  evaluation, production readiness) move into the phases that build each component.
- **Reason:** The user chose to start building the backend; each concept is easier to learn when
  it is immediately implemented. Every phase already begins with its concepts.

## TD-012: Project name Knowrix

- **Date:** 2026-11-30 (Phase 1)
- **Decision:** The product is named **Knowrix**. GitHub repository `karthikeya0407/knowrix`,
  local folder `C:\dev\knowrix`, backend package `knowrix-backend`.
- **Previous name:** `rag-platform`. GitHub redirects the old repository URL to the new one.
- **Reason:** A distinct product name for the portfolio, chosen while the project was small,
  so the rename touched only a few files.

## TD-013: Backend-first development track

- **Date:** 2026-11-30 (Backend Phase 1)
- **Decision:** Build the backend first, following the 20 phases in
  [BACKEND_ROADMAP.md](BACKEND_ROADMAP.md). The frontend and concept lessons 3–7 follow later.
- **Previous plan:** The combined roadmap in [ROADMAP.md](ROADMAP.md), whose Phase 0 is complete.
- **Reason:** The user asked to build the backend first. The backend roadmap is more detailed
  (separate phases for the database, auth, the document API, citations and caching).

## TD-014: Backend runs on the python.org build of Python 3.12

- **Date:** 2026-11-30 (Backend Phase 1)
- **Decision:** `backend/.python-version` pins 3.12, and `requires-python = ">=3.12,<3.13"`. The
  virtual environment uses the signed python.org CPython 3.12.10.
- **Context:** The backend virtual environment had been created on the uv-managed CPython 3.15.1.
  Windows Smart App Control blocked its unsigned `_ctypes` extension ("An Application Control
  policy has blocked this file"), so importing the dependencies failed.
- **Alternatives:** Turn off Smart App Control (rejected: weakens the machine's security);
  stay on 3.15 (rejected: blocked, and many ML libraries do not support it yet).
- **Consequence:** Upper bound `<3.13` prevents an accidental interpreter upgrade. Revisit when
  the ML dependencies (Phase 7) support a newer version.

## TD-015: Dependencies added only when a phase needs them

- **Date:** 2026-11-30 (Backend Phase 1)
- **Decision:** `fastapi[standard]` was replaced by `fastapi`, `uvicorn[standard]` and
  `pydantic-settings`. Development tools live in the uv `dev` dependency group.
- **Reason:** `fastapi[standard]` pulls in packages Phase 1 does not use (CLI, email validation,
  templating). Fewer packages means a smaller attack surface and faster installs.
- **Phase 1 runtime dependencies:** fastapi 0.165.0, pydantic-settings 2.16.3,
  uvicorn[standard] 0.55.0. **Dev:** pytest 9.2.0, httpx2 2.17.0, ruff 0.17.6.

## TD-016: Run Python tools with `python -m`

- **Date:** 2026-12-02 (Backend Phase 1)
- **Decision:** Start tools as `uv run python -m uvicorn ...` and `uv run python -m pytest`.
- **Reason:** uv generates small `.exe` launchers (`uvicorn.exe`, `pytest.exe`) on this machine.
  They are unsigned, so Smart App Control blocks them (os error 4551). `python -m` runs the same
  code through the signed `python.exe`. See KNOWN_ISSUES KI-005.

## TD-017: Application factory and lifespan

- **Date:** 2026-12-02 (Backend Phase 1)
- **Decision:** `create_app(settings)` builds the app; `app = create_app()` at module level is
  what Uvicorn serves. Startup and shutdown code lives in the `lifespan` context manager.
- **Reason:** Tests build a fresh app with their own settings for every test, so tests cannot
  affect each other or depend on a developer's `.env`. `lifespan` replaces the deprecated
  `on_event` hooks.

## TD-018: Request middleware written as plain ASGI

- **Date:** 2026-12-02 (Backend Phase 1)
- **Decision:** `RequestContextMiddleware` is a plain ASGI class, not `BaseHTTPMiddleware` or
  `@app.middleware("http")`.
- **Reason:** Plain ASGI middleware avoids the known limitations of `BaseHTTPMiddleware`
  (context-variable propagation, extra overhead, edge cases with streaming responses, which
  Phase 12 needs) and passes the response through untouched except for one header.
- **Behaviour:** Reuses an incoming `X-Request-ID` only if it matches `[A-Za-z0-9._-]{1,64}`,
  otherwise generates a UUID4 hex. Logs method, path, status and duration; never the query string.

## TD-019: One error format for every error response

- **Date:** 2026-11-30 (Backend Phase 1)
- **Decision:** Every error is returned as
  `{"error": {"code", "message", "request_id", "details"}}`. Expected errors subclass `AppError`;
  validation errors, HTTP errors and unexpected exceptions have their own handlers.
- **Reason:** Clients handle one shape; `request_id` links a user's bug report to the server log.
  Stack traces, exception messages and rejected input are never returned (SECURITY.md).

## TD-020: Liveness and readiness are separate endpoints

- **Date:** 2026-12-02 (Backend Phase 1)
- **Decision:** `GET /health` never touches a dependency. `GET /health/ready` runs every
  registered readiness check concurrently, each with a 2-second timeout, and returns 503 if any
  fails. Checks register in `app.state.readiness_checks`.
- **Reason:** Container platforms restart a service whose liveness fails, but only stop routing
  traffic when readiness fails. A database outage must not cause restart loops.

## TD-021: Database interface defined as a Protocol

- **Date:** 2026-12-05 (Backend Phase 1)
- **Decision:** `app/db/interface.py` defines a `Database` Protocol (`ping()`, `close()`) and
  `attach_database()`, which stores the database on `app.state` and registers its readiness check.
- **Reason:** Phase 2 plugs in PostgreSQL without changing the health endpoints or the lifespan;
  tests plug in a fake database. A Protocol needs no shared base class.

## TD-022: httpx2 for the test client

- **Date:** 2026-12-05 (Backend Phase 1)
- **Decision:** Use `httpx2` instead of `httpx` as the HTTP client behind FastAPI's `TestClient`.
- **Reason:** Starlette 1.10 deprecates `httpx` for its test client
  (`StarletteDeprecationWarning: ... install httpx2 instead`). The test suite turns warnings into
  errors, so deprecations surface immediately.

## TD-023: Interactive API docs disabled in production

- **Date:** 2026-12-02 (Backend Phase 1)
- **Decision:** `/docs` and `/api/v1/openapi.json` are served only when
  `KNOWRIX_ENVIRONMENT` is not `production`. ReDoc is disabled.
- **Reason:** The schema maps every endpoint; production does not need to publish it.
  Verified: both return 404 when the environment is `production`.

## Pending decisions

| Topic | Decide in (backend phase) |
|---|---|
| Sync vs async SQLAlchemy sessions, driver (asyncpg / psycopg 3) | 2 |
| Primary key type (UUID vs integer) | 2 |
| Token storage and revocation strategy | 3 |
| File storage location for uploads | 4 |
| CPU vs GPU for embeddings and reranking | 7 |
| Sparse retrieval implementation (PostgreSQL FTS vs true BM25) | 9 |
| LLM provider and model | 12 |
| Trace storage backend (e.g. Grafana Tempo, Jaeger) | 17 |
| Hosting provider | 20 |

Decided: repository visibility is **public** (Phase 0).
