# Project Status

_Last updated: 2026-12-05_

## Current phase

**Backend Phase 1: Backend Architecture and Foundation**: complete, awaiting gate approval.
Completion report: [phase-reports/BACKEND_PHASE_1_REPORT.md](phase-reports/BACKEND_PHASE_1_REPORT.md).

Since 2026-11-30 the project follows the backend track in
[BACKEND_ROADMAP.md](BACKEND_ROADMAP.md) (20 backend phases). Phase 0 of the original
[ROADMAP.md](ROADMAP.md) (environment setup) is complete; the frontend and the remaining concept
lessons follow after the backend (TECHNICAL_DECISIONS TD-013).

## Backend Phase 1 checklist

### Audit and environment

- [x] Repository, `pyproject.toml` and `uv.lock` audited
- [x] Python compatibility checked: uv-managed CPython 3.15.1 is blocked by Windows Smart App
      Control; backend moved to the signed python.org Python 3.12.10 (TD-014)
- [x] Dependencies slimmed to what Phase 1 uses (TD-015)

### Application foundation

- [x] Configuration with Pydantic Settings, `KNOWRIX_` prefix, `.env` + `.env.example`
- [x] Structured logging (JSON or console) with a request ID on every line
- [x] Centralized exception handling with one error format
- [x] Request middleware: request ID + access log
- [x] API versioning under `/api/v1`
- [x] Health endpoints: `GET /api/v1/health`, `GET /api/v1/health/ready`
- [x] CORS restricted to configured origins
- [x] Application factory (`create_app`) and lifespan (startup / shutdown)
- [x] Initial database integration interface (`app/db/interface.py`)

### Quality

- [x] Dev tools: pytest, httpx2, Ruff
- [x] 15 automated tests passing
- [x] Ruff lint and format checks passing
- [x] Server run manually; `/docs` opened in the browser; endpoints called from Swagger UI

### Documentation and gate

- [x] Phase 1 documentation written
- [x] Phase 1 completion report
- [ ] Documentation committed and pushed
- [ ] Approval: "PHASE COMPLETED — START NEXT PHASE"

## Running the backend

All commands run from `C:\dev\knowrix\backend`.

| Task | Command |
|---|---|
| Start the server | `uv run python -m uvicorn app.main:app --reload` |
| Run the tests | `uv run python -m pytest -v` |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |

Use `python -m` for uvicorn and pytest: their `.exe` launchers are blocked by Smart App Control
(KNOWN_ISSUES KI-005).

## Development environment

Verified 2026-11-30; backend Python re-verified 2026-12-05.

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 10.0.26300 |
| CPU | AMD Ryzen 7 7445HS (6 cores / 12 threads) |
| RAM | 15.2 GB usable |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB, driver 610.91; AMD Radeon 740M (integrated) |
| Free disk | C: 33.2 GB, D: 99.9 GB, E: 99.9 GB (see KNOWN_ISSUES KI-001) |
| Shell | PowerShell 7.7.0 (Windows Terminal default profile) |
| Git | 2.56.1.windows.1 |
| Backend Python | 3.12.10 (python.org build, pinned via `.python-version`) |
| uv | 0.13.5 |
| GitHub CLI | 2.106.0 |
| Docker | Client 29.9.2, Compose v5.6.0, on WSL 2 (engine verified with `hello-world`) |
| VS Code | 1.143.0 |
| Node.js | v26.13.1 (needed for the frontend) |

## Backend Phase 2: in progress (approved 2026-12-05)

- [x] PostgreSQL 18.7 + pgvector 0.8.7 in Docker (`docker-compose.yml`, root `.env.example`)
- [x] SQLAlchemy 2.0.59, psycopg 3.3.9, Alembic 1.20.1 installed (2.1 and asyncpg are blocked
      by Smart App Control)
- [x] Database settings in `config.py` and `backend/.env.example`; app logs in successfully
- [x] `app/db/postgres.py` (`PostgresDatabase`) plugged into `create_app`
- [x] Tests use `FakeDatabase` (`tests/fakes.py`, `conftest.py`); 16 tests pass (commit `1f0790d`)
- [x] pgvector Python package 0.5.1 added (`pyproject.toml`/`uv.lock`, not committed yet)
- [x] Models: 13 tables in `backend/app/models/` (base, users, documents, chat, evaluation,
      audit, `__init__`); verified against a throwaway database (not committed yet)
- [x] Alembic set up: `alembic init -t async`, then `env.py` (URL from settings, Windows
      SelectorEventLoop), `script.py.mako` (modern types, pgvector import), `alembic.ini`
      (no `sqlalchemy.url`, Ruff post-write hooks). Run it as `uv run python -m alembic`.
- [x] First migration `5d4173b6cd21` (create initial schema, plus `CREATE EXTENSION vector`)
      applied to the real database; `alembic check` reports no drift
- [ ] Windows event loop for async psycopg in real-database tests and the server without `--reload`
- [ ] Repositories, transactions, database error handling, database tests
- [ ] Docs, Phase 2 report, gate

Models and migration committed and pushed (`02f730f`).

**Resume point (Step 12):** session dependency (`app/db/session.py`), repositories
(`app/repositories/`), database error handling (409 / 503), `passive_deletes="all"` on the
one-to-many relationships, real-database tests in `tests/integration/` (database
`knowrix_test`). The server can run without `--reload` using
`--loop asyncio:SelectorEventLoop`. Docker Desktop must be running.

Step 12 is complete: 26 tests pass (16 old + 2 database-error tests + 8 real-database
tests), and Ruff is clean. **Next: commit Step 12**, then the Phase 2 docs and report, then the gate.
