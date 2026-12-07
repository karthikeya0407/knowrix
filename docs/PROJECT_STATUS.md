# Project Status

_Last updated: 2026-12-07_

## Current phase

**Backend Phase 3: Authentication and Authorization**: complete, **awaiting gate approval**
(2026-12-07). Report:
[phase-reports/BACKEND_PHASE_3_REPORT.md](phase-reports/BACKEND_PHASE_3_REPORT.md).

Backend Phase 4 (Document Management API) starts only after the approval
"PHASE COMPLETED — START NEXT PHASE".

The project follows the backend track in [BACKEND_ROADMAP.md](BACKEND_ROADMAP.md)
(20 backend phases). Phase 0 of the original [ROADMAP.md](ROADMAP.md) (environment setup) is
complete; the frontend and the remaining concept lessons follow after the backend
(TECHNICAL_DECISIONS TD-013).

| Phase | Status |
|---|---|
| Phase 0: Environment setup | Complete |
| Backend Phase 1: Architecture and Foundation | Complete (approved 2026-12-05) |
| Backend Phase 2: Database Architecture and Persistence | Complete (approved 2026-12-07) |
| Backend Phase 3: Authentication and Authorization | **Complete, awaiting approval** |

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
- `backend/.env` must contain `KNOWRIX_JWT_SECRET_KEY` (at least 32 characters), or the app
  will not start (TD-037).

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

**Commit and push the Phase 3 documentation** (from `C:\dev\knowrix`, leaving out
`.vscode/settings.json`), then approve the gate.

Open items carried forward: KNOWN_ISSUES KI-014 to KI-020 (authentication limits), free space
on C: before Phase 7 (KI-001), delete `C:\dev\rag-platform` (KI-006).

`.vscode/settings.json` has an uncommitted change made by VS Code itself
(`"python.terminal.useEnvFile": true`); it is deliberately left out of commits.
