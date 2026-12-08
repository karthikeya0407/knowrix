# Backend Phase 4 Completion Report: Document Management API

- **Date:** 2026-12-07 (started and finished the same day, after the Phase 3 approval)
- **Status:** Complete; gate approved on 2026-12-08
- **Commits:** `15dbd56` (documents: 19 files), plus this documentation commit

## Objective

Logged-in users can upload documents, add newer versions, list, read and delete them, and
see their status. Every file is checked before it is stored; nobody can see another user's
documents. No parsing, chunking or search (those start in Phase 5).

## Delivered

| Deliverable | Evidence |
|---|---|
| Endpoints | `POST /api/v1/documents/upload`, `POST /{id}/versions`, `GET /documents`, `GET /{id}`, `GET /{id}/status`, `DELETE /{id}` ([API_DOCUMENTATION.md](../API_DOCUMENTATION.md#document-endpoints)) |
| Ownership | Every query limited by owner; 404 for other users' documents; administrators see all (TD-045) |
| Upload checks | PDF, DOCX, TXT, Markdown, HTML; type by extension **and** content; cleaned names; size; SHA-256 (TD-043); `app/core/files.py` |
| Size limit | `BodySizeLimitMiddleware`: 413 in the JSON format, before the body is read when possible (TD-044) |
| Storage | `FileStorage` Protocol + `LocalFileStorage` in `KNOWRIX_UPLOAD_DIR`; generated names; whole-or-nothing writes (TD-042) |
| Versions | Next number under a row lock; same file type required; duplicates 409 (TD-046) |
| Consistency | Database first, files second; a failed upload removes its file (TD-047) |
| Audit log | `document.uploaded`, `document.version_added`, `document.deleted`, with the document as target |
| Repositories | `DocumentRepository`, `DocumentVersionRepository`; `AuditEventRepository.record` with target |
| Service | `DocumentService` (second service, after `AuthService`) |
| Configuration | `KNOWRIX_UPLOAD_DIR` (default `uploads`), `KNOWRIX_MAX_UPLOAD_BYTES` (default 25 MB); `.env.example` |
| Bug fix | Endpoints read the app's own settings, not the cached `.env` ones (TD-048) |
| Tests | 46 new: 29 without the database, 17 integration (100 in total) |
| Database | No migration needed: the Phase 2 tables were used as designed |

## New dependency

| Package | Version | Why | Smart App Control |
|---|---|---|---|
| python-multipart | 0.0.34 | FastAPI needs it to receive files and form fields (TD-041) | Pure Python; imported in a throwaway environment first |

## Verification (2026-12-07)

| Check | Result |
|---|---|
| `uv run python -m pytest -q` (user's run) | ✅ 100 passed, 0 warnings, 14.22 s |
| `uv run python -m pytest -m "not integration"` | ✅ 59 passed, 41 deselected |
| `uv run ruff check .` / `ruff format --check .` | ✅ All checks passed / 58 files formatted |
| `uv run python -m alembic check` / `current` | ✅ no new upgrade operations / `839f67df9b62 (head)` |
| Every user-written file compared with the tested draft | ✅ identical (two needed `ruff format` for a trailing line of spaces) |
| Live server: the six routes in the OpenAPI schema | ✅ |
| Manual `/docs` test with a new made-up account | ✅ `.txt` upload 201 (row, version, hash, audit event and stored file checked in the database and on disk); a picture refused with 415 |
| Staged diff scanned before the commit | ✅ no `.env`, `uploads` or `.vscode`; neither real secret; no tokens; no private email |
| Commit uses the GitHub noreply email; `main` pushed | ✅ `0802c63..15dbd56` |

Full results: [TESTING_REPORT.md](../TESTING_REPORT.md).

## Security review

Details in [SECURITY.md](../SECURITY.md).

- Every document endpoint needs a login; other users' documents look like missing ones (404).
- File types are proven by content; the client's `Content-Type` is ignored; a program renamed
  to `.pdf` is refused (tested).
- File names never reach the disk; storage keys are generated and checked to stay inside the
  upload folder (path traversal tested at three levels).
- Oversized requests are stopped before they fill the disk or memory.
- The storage location is never returned; file names and contents never go into the audit log.
- **Not yet protected:** no storage quota per user (KI-022); files are type-checked, not
  scanned (KI-023); DOCX decompression must be limited when parsing starts (KI-024); still no
  rate limiting (KI-015). The API must still run only on a developer machine.

## Performance review

No load benchmarks were run. Measured once (5 runs each, data in memory): checking a 25 MB
text file takes a median 60.3 ms, a 25 MB PDF 38.0 ms, and saving 25 MB 32.1 ms. Both run in
worker threads, off the event loop. Details: [PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md).

## Documentation

- **Updated:** TECHNICAL_DECISIONS (TD-041 to TD-048; file storage is no longer pending),
  KNOWN_ISSUES (KI-021 to KI-024; KI-001 disk re-checked: 23.0 GB on C:), SECURITY,
  API_DOCUMENTATION (document endpoints, new error codes), DATABASE_SCHEMA (document columns
  as used, document audit actions, Phase 4 repositories; a broken table line fixed),
  TESTING_REPORT, PERFORMANCE_REPORT, BACKEND_ARCHITECTURE (version 4.0), BACKEND_ROADMAP
  (Phase 5 preview), CHANGELOG, PROJECT_STATUS, README.
- **New:** this report.

## Problems met and how they were solved

| Problem | Root cause | Fix |
|---|---|---|
| FastAPI's built-in body limit answered 413 in plain text | Starlette's limit middleware builds its own response | Own `BodySizeLimitMiddleware` with the standard error format (TD-044) |
| A file over a test app's upload limit was accepted | `SettingsDep` read the cached `.env` settings, not the app's own | `get_app_settings` (TD-048); found by the draft tests before anything was committed |
| Two lint errors in the draft tests | A long docstring; a blocking file check in an async test | Docstring shortened; `ASYNC240` ignored in `tests/` only |
| A line of spaces at the end of two pasted files | VS Code auto-indent after the last line | `ruff format` on those files |
| One of my commands created an empty `pyproject.toml` in the repository root | A PowerShell command used .NET file paths relative to the wrong folder | Spotted at once (0 bytes, created seconds earlier), deleted; never committed |
| `/docs` uploads returned 401 | The token was not entered with **Authorize** ("Not authenticated." means no token was sent) | Pasted the token and clicked **Authorize** in the popup |

## Incomplete or deferred work

| Item | Status |
|---|---|
| Clean-up of unused uploaded files | Phase 15 (KI-021) |
| Per-user storage quotas | Phase 16 (KI-022) |
| Malware scanning; safe headers for any download endpoint | Phase 18 / with a download endpoint (KI-023) |
| DOCX decompression limits | Phase 5 (KI-024) |
| Tests for simultaneous version uploads and failed file removal | Reviewed in code; tests later (TESTING_REPORT gaps) |
| A download endpoint | Not in the planned endpoint list; not built |
| Free space on C: (23.0 GB) | Before Phase 7 (KI-001) |
| Delete old `C:\dev\rag-platform` folder | Open (KI-006) |

## Lessons learned

- Test the framework's built-in features against your own rules: FastAPI's size limit worked,
  but broke the error format.
- Give test apps their own settings: here a small test limit exposed a real bug, because the
  endpoints were not reading the settings the app was created with.
- Decide the failure order (database first, files second) before writing the code; then every
  failure leaves something harmless behind.
- The error message tells you which step failed: "Not authenticated." meant no token was sent,
  not that the token was wrong.

## Gate

Phase 5 (Document Ingestion Pipeline) starts only after the approval:
**"PHASE COMPLETED — START NEXT PHASE"**.
