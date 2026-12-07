# Project Status

_Last updated: 2026-12-07_

## Current phase

**Backend Phase 2: Database Architecture and Persistence**: complete, awaiting gate approval.
Completion report: [phase-reports/BACKEND_PHASE_2_REPORT.md](phase-reports/BACKEND_PHASE_2_REPORT.md).

The project follows the backend track in [BACKEND_ROADMAP.md](BACKEND_ROADMAP.md)
(20 backend phases). Phase 0 of the original [ROADMAP.md](ROADMAP.md) (environment setup) is
complete; the frontend and the remaining concept lessons follow after the backend
(TECHNICAL_DECISIONS TD-013).

| Phase | Status |
|---|---|
| Phase 0: Environment setup | Complete |
| Backend Phase 1: Architecture and Foundation | Complete (approved 2026-12-05) |
| Backend Phase 2: Database Architecture and Persistence | **Complete, awaiting approval** |
| Backend Phase 3: Authentication and Authorization | Not started |

## Backend Phase 2 checklist

### Infrastructure and configuration

- [x] PostgreSQL 18.7 + pgvector 0.8.7 in Docker (`docker-compose.yml`, root `.env.example`)
- [x] SQLAlchemy 2.0.59 (async), psycopg 3.3.9, Alembic 1.20.1, pgvector 0.5.1 (TD-025)
- [x] Database settings in `config.py` and `backend/.env.example`; the user's own password,
      stored only in the ignored `.env` files
- [x] `PostgresDatabase` with a connection pool, attached to readiness

### Schema

- [x] 13 models in `app/models/` with UUID v7 keys, constraints, indexes and timestamps
- [x] Alembic configured; migration `5d4173b6cd21` applied; `alembic check` clean

### Data access

- [x] One session per request with rollback on failure (`app/db/session.py`)
- [x] Repositories (`app/repositories/`)
- [x] Database errors: 409 for rule violations, 503 for outages
- [x] Windows event loop handled (TD-029)

### Quality

- [x] 26 tests pass (8 against a separate migrated database)
- [x] Ruff lint and format clean
- [x] Live checks: readiness against PostgreSQL, outage and recovery

### Documentation and gate

- [x] Phase 2 documentation and completion report
- [ ] Documentation committed and pushed
- [ ] Approval: "PHASE COMPLETED — START NEXT PHASE"

## Running the backend

Start **Docker Desktop** first. Then:

| Task | Folder | Command |
|---|---|---|
| Start PostgreSQL | `C:\dev\knowrix` | `docker compose up -d` |
| Apply migrations | `C:\dev\knowrix\backend` | `uv run python -m alembic upgrade head` |
| Start the server | `C:\dev\knowrix\backend` | `uv run python -m uvicorn app.main:app --reload --port 8001` |
| Run the tests | `C:\dev\knowrix\backend` | `uv run python -m pytest -v` |
| Lint | `C:\dev\knowrix\backend` | `uv run ruff check .` |
| Format | `C:\dev\knowrix\backend` | `uv run ruff format .` |
| Git | `C:\dev\knowrix` | `git status`, `git add`, `git commit`, `git push` |

- Use `python -m` for uvicorn, pytest and alembic: their `.exe` launchers are blocked by Smart
  App Control (KNOWN_ISSUES KI-005).
- Port 8001 because another local project uses 8000 (KI-012).
- Without `--reload`, add `--loop asyncio:SelectorEventLoop` (KI-011).

## Development environment

Verified 2026-11-30; backend Python re-verified 2026-12-05; disk re-checked 2026-12-07.

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 10.0.26300 |
| CPU | AMD Ryzen 7 7445HS (6 cores / 12 threads) |
| RAM | 15.2 GB usable |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB, driver 610.91; AMD Radeon 740M (integrated) |
| Free disk | C: 23.7 GB (2026-12-07), D: 99.9 GB, E: 99.9 GB (see KNOWN_ISSUES KI-001) |
| Shell | PowerShell 7.7.0 (Windows Terminal default profile) |
| Git | 2.56.1.windows.1 |
| Backend Python | 3.12.10 (python.org build, pinned via `.python-version`) |
| uv | 0.13.5 |
| GitHub CLI | 2.106.0 |
| Docker | Client 29.9.2, Compose v5.6.0, on WSL 2 |
| PostgreSQL | 18.7 with pgvector 0.8.7 (container `knowrix-postgres`) |
| VS Code | 1.143.0 |
| Node.js | v26.13.1 (needed for the frontend) |

## Resume point

Phase 2 is complete. **Next:** commit and push the Phase 2 documentation (from
`C:\dev\knowrix`: `git add docs README.md`, commit, push), then wait for the approval
"PHASE COMPLETED — START NEXT PHASE" before starting Phase 3.

`.vscode/settings.json` has an uncommitted change made by VS Code itself
(`"python.terminal.useEnvFile": true`); it is deliberately left out of commits.
