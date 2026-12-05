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

### Changed

- 2026-11-30: Concept lessons 3–7 moved to the phases that build each component (TD-011).
- 2026-11-30: PROJECT_STATUS updated with verified tool versions and drive space.
- 2026-11-30: Project renamed from `rag-platform` to **Knowrix** (TD-012).
- 2026-11-30: Development switched to the backend-first track (TD-013).
- 2026-11-30: Backend interpreter moved from CPython 3.15.1 to python.org 3.12.10 (TD-014).
- 2026-11-30: `fastapi[standard]` replaced by `fastapi` + `uvicorn[standard]` (TD-015).
- 2026-12-05: Dev HTTP client `httpx` replaced by `httpx2` (TD-022).
