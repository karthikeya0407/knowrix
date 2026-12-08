# Project Status

_Last updated: 2026-12-08_

## Current phase

**Backend Phase 5: Document Ingestion Pipeline**: in progress (started 2026-12-08).

Backend Phase 4 is complete and approved (2026-12-08). Report:
[phase-reports/BACKEND_PHASE_4_REPORT.md](phase-reports/BACKEND_PHASE_4_REPORT.md).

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
| Backend Phase 5: Document Ingestion Pipeline | **In progress** |

## Backend Phase 5 plan

Goal (master instruction): a reliable multi-format engine that turns each uploaded file into
clean text **with provenance** (which page, which section, which version it came from),
handling corrupted, scanned, empty and large files, tables, and headers and footers.

Design (decisions recorded in TECHNICAL_DECISIONS when the phase is documented):

- **Parsers, one per format, behind one interface:** PDF with `pdfplumber` (text, tables and
  positions, so repeated headers and footers can be found); DOCX with `python-docx`
  (paragraphs, headings, tables) after a ZIP-size check (KNOWN_ISSUES KI-024); HTML with
  `beautifulsoup4` and Python's own `html.parser` (scripts, styles and page navigation
  removed); TXT and Markdown without a library.
- **Cleaning and normalisation:** Unicode NFC, consistent line breaks and spaces, hyphenated
  line ends joined, repeated headers and footers and page numbers removed.
- **Metadata:** page count, title and author where the file has them, word and character
  counts, pages without text.
- **Duplicate detection:** a hash of the normalised text, so the same content uploaded as a
  different file is recognised.
- **Storage:** a new table for the extracted text blocks (page, section, kind such as heading
  / paragraph / table, position), plus extracted metadata on the version; one Alembic
  migration.
- **Running it:** automatically after each upload or new version, in the background inside
  the server for now (a `processing_jobs` row tracks it; the document status goes
  `uploaded` → `processing` → `ready` or `failed`). Celery workers replace this in Phase 15.
- **Errors:** a corrupted, password-protected or empty file marks the job and document
  `failed` with a short, safe reason; nothing crashes and nothing leaks internals.
- **OCR for scanned PDFs (user's decision, 2026-12-08): detect now, OCR later.** Pages with
  no extractable text are found and reported ("needs OCR"); a document with no text at all
  fails with that reason. Real OCR is added later in the Linux containers, so nothing new is
  installed on Windows.
- **Library check (2026-12-08):** pdfplumber 0.11.11 (with pdfminer.six, pypdfium2, Pillow,
  cryptography), python-docx 1.2.0 (with lxml 6.2.1) and beautifulsoup4 4.15.0 were installed
  in a throwaway environment; every compiled part imported **and** ran on small test files
  under Smart App Control. All are MIT / BSD / Apache licensed.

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
- Uploaded files go to `backend/uploads/` (ignored by Git). In `/docs`, log in, then paste the
  `access_token` into **Authorize** before calling document endpoints; tokens last 15 minutes.

## Development environment

Verified 2026-11-30; backend Python re-verified 2026-12-05; disk re-checked 2026-12-07.

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 10.0.26300 |
| CPU | AMD Ryzen 7 7445HS (6 cores / 12 threads) |
| RAM | 15.2 GB usable |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB, driver 610.91; AMD Radeon 740M (integrated) |
| Free disk | C: 23.0 GB (2026-12-07, end of Phase 4), D: 99.9 GB, E: 99.9 GB (see KNOWN_ISSUES KI-001) |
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

**Phase 5 code is written, tested and being committed (2026-12-08).** All files were
written by the user one at a time and matched Claude's tested draft exactly. Migration
`5ae1e4bc35c6` (document blocks) is applied to the development database. 166 tests pass;
Ruff format and lint are clean. A manual check against the running server passed (uploads in
every outcome, content, paging, processing again, 404 for other users' documents, audit
events without document text). Next: the Phase 5 documentation and completion report, then
the approval phrase. (OCR decided 2026-12-08: detect scanned pages now, OCR later.)

The development database holds the Phase 4 test document (a small `.txt` file owned by the
made-up account `tester2@example.com`); it has no processing job and stays "uploaded" until
`POST /api/v1/documents/{id}/process` is called for it. The made-up test accounts
`tester3@example.com` and `claude-check-…@example.com` were created for the Phase 5 manual
check (the second one's password was random and never kept).

Open items carried forward: KNOWN_ISSUES KI-021 to KI-024 (uploads), KI-014 to KI-020
(authentication limits), free space on C: before Phase 7 (KI-001), delete
`C:\dev\rag-platform` (KI-006). The throwaway database `knowrix_scratch` (used to test the
Phase 3 drafts) is kept for now at the user's request; it can be dropped at any time.

`.vscode/settings.json` has an uncommitted change made by VS Code itself
(`"python.terminal.useEnvFile": true`); it is deliberately left out of commits.
