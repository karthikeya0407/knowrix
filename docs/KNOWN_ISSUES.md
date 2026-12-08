# Known Issues

Bugs, risks and technical debt. Each item has a status: **Open**, **Mitigated** or **Resolved**.

## Environment and risks

### KI-001: Low free disk space

- **Status:** Open, getting worse
- **Detail:** 33.2 GB free on C: on 2026-11-30, 23.7 GB on 2026-12-07 after Docker and the
  PostgreSQL image (Docker now uses about 4 GB: images 2.2 GB, volumes 1.1 GB, build cache
  0.4 GB, stopped containers 0.3 GB), **23.0 GB at the end of Phase 4** (same day), and
  23.1 GB at the end of Phase 5 (2026-12-08).
  Uploaded files also go to C: by default (KI-022). PyTorch and ML models (Phase 7) will need
  roughly 10–20 GB more, and Docker's disk does not shrink automatically. Drives D: and E:
  each have 99.9 GB free.
- **Action:** Before Phase 7, either free C: to ~50 GB or move Docker Desktop's disk image to D:
  (Docker Desktop → Settings → Resources → Advanced → Disk image location).

### KI-002: Several Python versions installed

- **Status:** Mitigated
- **Detail:** Python 3.12.10, 3.15.1 (uv-managed) and 3.15.2 are installed. The `py` launcher
  defaults to 3.15.
- **Mitigation:** `.python-version` pins 3.12 (repository root and `backend/`); project code
  always runs via `uv run` (TECHNICAL_DECISIONS TD-001, TD-014). On 2026-11-30 the backend
  virtual environment was found on 3.15.1 and rebuilt on the python.org 3.12.10.

### KI-003: Celery does not officially support Windows

- **Status:** Mitigated (by design)
- **Mitigation:** Celery workers run in Linux containers (TD-009).

### KI-004: PostgreSQL full-text ranking is not true BM25

- **Status:** Open, to be investigated in Phase 6
- **Detail:** `ts_rank` / `ts_rank_cd` do not implement BM25's term-frequency saturation and
  document-length normalisation.
- **Action:** Compare PostgreSQL full-text search with a true BM25 implementation on the golden
  dataset and record the result.

### KI-005: Smart App Control blocks unsigned executables

- **Status:** Mitigated
- **Detail:** Windows Smart App Control blocks unsigned code (os error 4551, "An Application
  Control policy has blocked this file"). Seen twice:
  1. The uv-managed CPython 3.15.1 (its `_ctypes` extension), fixed by TD-014.
  2. The `uvicorn.exe` launcher in `.venv\Scripts`. `pytest.exe` is the same kind of launcher.
  3. Phase 2: `alembic.exe` (launcher); SQLAlchemy 2.1's Cython module `_collections_cy`;
     asyncpg's compiled `pgproto` module.
- **Mitigation:** Run tools as `uv run python -m <tool>` (TD-016). `ruff.exe` is not blocked.
  SQLAlchemy is pinned below 2.1 and psycopg 3 is used instead of asyncpg (TD-025). psycopg's
  binary package and pgvector import fine.
- **Watch for:** New native packages in later phases (PyTorch, sentence-transformers). Test
  their import as soon as they are added.

### KI-006: Old project folder still on disk

- **Status:** Open
- **Detail:** `C:\dev\rag-platform` is the copy from before the rename to Knowrix. It could not be
  renamed while in use, so the repository was re-cloned into `C:\dev\knowrix`.
- **Action:** Delete `C:\dev\rag-platform` once nothing has it open. All work is in
  `C:\dev\knowrix` and on GitHub. Still present on 2026-12-07.

### KI-010: SQLAlchemy held below 2.1

- **Status:** Open (by design)
- **Detail:** `sqlalchemy[asyncio]>=2.0.59,<2.1` because 2.1's compiled extension is blocked by
  Smart App Control (KI-005). 2.0 runs in pure-Python mode (`has_compiled_ext()` is `False`),
  which is slightly slower for large result sets. Not measured yet.
- **Action:** Revisit for the Linux containers (Phase 20), where Smart App Control does not apply.

### KI-011: Async psycopg needs the selector event loop on Windows

- **Status:** Mitigated
- **Detail:** On Windows, Python's default `ProactorEventLoop` cannot run async psycopg.
  `uv run python -m uvicorn app.main:app` **without** `--reload` uses that loop, so every
  database request would fail (readiness reports 503).
- **Mitigation:** Develop with `--reload`, or add `--loop asyncio:SelectorEventLoop`
  (verified 2026-12-06: readiness 200). Alembic and the integration tests select the loop
  themselves (TD-029). Linux is not affected.

### KI-012: Port 8000 is used by another local project

- **Status:** Open (local only)
- **Detail:** A container from another project on this machine publishes port 8000, so the
  Knowrix development server runs on `--port 8001`. That container is not part of Knowrix and
  is never touched.
- **Action:** None for Knowrix. Use `--port 8001` locally.

### KI-013: Smart App Control blocked psycopg's bundled OpenSSL DLL once

- **Status:** Open, watching
- **Detail:** On 2026-12-07 at 15:45, the first test run of the day failed to import psycopg:
  "DLL load failed while importing pq: An Application Control policy has blocked this file".
  The Windows Code Integrity log shows one enforced block (events 3077 and 3033) of
  `libcrypto-3-x64-...dll`, which `psycopg-binary` bundles. The next full run passed (26 of 26),
  and 8 further imports in fresh processes all loaded the binary implementation. No earlier
  block of these files appears in the log.
- **Likely cause:** Smart App Control decides from cloud reputation; a slow or failed lookup
  can block an unsigned file that is normally allowed. Not confirmed.
- **Workaround:** Run the command again. If it starts happening regularly, the options are a
  signed system `libpq` (psycopg's pure-Python mode) or running the backend in Docker.
  Linux containers are not affected.
- **How to check:** `Get-WinEvent -LogName "Microsoft-Windows-CodeIntegrity/Operational"` and
  look for event 3077 naming a file in `.venv`.

## Authentication (Backend Phase 3)

### KI-014: Password hashing blocks the event loop

- **Status:** Open
- **Detail:** Argon2id takes about 80 ms per hash or check on this laptop (measured
  2026-12-07). Register and login run it directly inside `async` code, so while one password
  is checked, the server cannot handle any other request.
- **Fix:** Run hashing in a worker thread (`anyio.to_thread.run_sync`). Do it in Phase 16
  (performance), or earlier if logins become frequent.

### KI-015: No rate limiting on login and registration

- **Status:** Open
- **Detail:** Nothing limits how many passwords one client can try. The slow hash (KI-014)
  and the audit log of failures (`auth.login_failed`) make attacks slower and visible, but do
  not stop them.
- **Fix:** Per-IP and per-account limits, planned with Redis in Phase 16. Until then the API
  must only run on a developer machine.

### KI-016: No way to create an administrator through the app

- **Status:** Open
- **Detail:** Every new account gets the `user` role. The `administrator` role exists, and
  `require_role("administrator")` works (tested), but only SQL can give it to someone.
- **Fix:** A small management command or an admin-only endpoint when the first
  administrator feature is built.

### KI-017: Access tokens stay valid until they expire

- **Status:** Mitigated (by design)
- **Detail:** Logout and refresh-token reuse revoke refresh tokens only. An access token that
  was already issued keeps working until it expires, at most 15 minutes later.
- **Mitigation:** The short lifetime; and disabled accounts are refused immediately, because
  the user is re-read on every request (TD-039).

### KI-018: Old refresh tokens are never deleted

- **Status:** Open
- **Detail:** Every login and refresh adds a row to `refresh_tokens`; used, revoked and expired
  rows stay forever.
- **Fix:** A periodic clean-up job (background jobs arrive in Phase 15).

### KI-019: Integration tests need the JWT secret from `backend/.env`

- **Status:** Open
- **Detail:** The integration tests read `backend/.env` (for the database password, and now
  the JWT secret). Without `KNOWRIX_JWT_SECRET_KEY`, `create_app` refuses to start, so those
  tests error instead of running. The fast tests use their own fake key and are not affected.
- **Fix:** CI (Phase 19) must provide both values as secrets.

### KI-020: Registration reveals whether an email has an account

- **Status:** Open (accepted for now)
- **Detail:** Registering an email that is already taken returns 409 "An account with this
  email already exists." Login does not leak this (TD-040), but registration does.
- **Fix:** Revisit if email verification is added: then registration can always answer the
  same way and send an email instead.

## Documents and uploads (Backend Phase 4)

### KI-021: Unused files are never cleaned up

- **Status:** Open
- **Detail:** By design (TD-047), failures leave an unused file rather than a missing one:
  a file whose removal fails after a delete, or a file saved just before the process crashed
  and before its row was committed, stays in the upload folder with no row pointing to it.
- **Fix:** A periodic job that compares the folder with `document_versions.storage_path`
  (background jobs arrive in Phase 15).

### KI-022: No storage quota per user

- **Status:** Open
- **Detail:** Each file is limited to 25 MB, but nothing limits how many files a user uploads.
  The default upload folder is on C:, which has little free space (KI-001: 23.0 GB on
  2026-12-07).
- **Fix:** Per-user quotas with the rate limits in Phase 16. Locally, `KNOWRIX_UPLOAD_DIR` can
  point to another drive (for example `D:\knowrix-uploads`).

### KI-023: Uploaded files are type-checked, not scanned

- **Status:** Open (accepted for now)
- **Detail:** The content check proves the type (TD-043), not that a file is harmless: a PDF can
  still contain malicious content, and an HTML file can contain scripts. Today no endpoint
  sends a stored file back, so nothing is opened or shown in a browser.
- **Fix:** Before any download endpoint exists, serve files with
  `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`. Malware scanning is
  considered in Phase 18 (security testing).

### KI-024: DOCX files are ZIP archives that could expand enormously

- **Status:** Resolved (Backend Phase 5, 2026-12-08)
- **Detail:** Phase 4 only read a DOCX file's list of contents. Phase 5 opens DOCX files to
  read their text, so a "ZIP bomb" (a small file that expands to gigabytes) became possible.
- **Fix:** before opening, the parser checks the ZIP directory: at most 5000 entries and
  200 MB of declared uncompressed data, otherwise the job fails with `too_large`
  (TECHNICAL_DECISIONS TD-053). Covered by `test_word_file_that_expands_too_much_is_refused`
  and `test_word_file_with_too_many_parts_is_refused`.

## Ingestion (Backend Phase 5)

### KI-025: Processing stops when the server restarts

- **Status:** Mitigated
- **Detail:** documents are processed inside the server process (TD-055). Stopping the
  server, a crash, or `--reload` after a file is saved ends any processing in progress.
- **Mitigation:** at startup such jobs are marked `failed` with a message saying the server
  restarted (TD-056); `POST /api/v1/documents/{id}/process` starts them again. Tested.
- **Fix:** separate worker processes with retries (Celery + Redis, Phase 15).

### KI-026: Startup recovery assumes one server process

- **Status:** Open (development runs one process)
- **Detail:** with several server processes (for example `uvicorn --workers 4`), one process
  starting would mark jobs that another process is still running as failed. Their work would
  still finish, but the document could briefly show `failed`.
- **Rule until Phase 15:** run one server process.
- **Fix:** Phase 15 workers own their jobs (with heartbeats or task acknowledgement).

### KI-027: Parsing large files slows other requests

- **Status:** Open
- **Detail:** parsing runs in a worker thread, so the event loop is not blocked, but it is
  Python work that holds the interpreter lock: a large PDF (about 7 s for 100 dense pages,
  PERFORMANCE_REPORT) slows other requests while it runs. The whole file is also loaded into
  memory (at most 25 MB by default), and several uploads at once are parsed at the same time
  in the same process.
- **Fix:** separate worker processes (Phase 15); measure under load in Phase 16.

### KI-028: Documents uploaded before Phase 5 have no processing job

- **Status:** Open (development data only)
- **Detail:** documents uploaded in Phase 4 stay `uploaded`, because no job was created for
  them. The development database has one such test document.
- **Fix:** `POST /api/v1/documents/{id}/process` creates the job and processes it (TD-059).

### KI-029: Scanned pages are not read (no OCR)

- **Status:** Open (accepted: the user's decision, TD-054)
- **Detail:** pages that are pictures have no text. They are listed in `pages_without_text`
  with `needs_ocr`; a PDF made only of such pages fails with `needs_ocr`. Images inside DOCX
  and HTML files are also not read.
- **Fix:** OCR in the Linux containers (Tesseract or similar), in a later phase, so nothing
  native is installed on Windows.

### KI-030: PDF layout rules are heuristics

- **Status:** Open
- **Detail:** headings are found by font size, paragraphs by gaps, tables by ruled lines, and
  headers and footers by repetition (TD-052). Multi-column pages may be read across the
  columns; tables without lines become paragraphs; headings in the body font size become
  paragraphs; a header that appears on fewer than half of the pages is kept.
- **Fix:** measure on real documents when the evaluation data set exists (Phase 14); adjust
  the rules or consider a layout model then.

### KI-031: Markdown emphasis and list markers stay in the text

- **Status:** Open (low impact)
- **Detail:** the Markdown reader turns links and images into their text, but keeps `**bold**`,
  `_italic_` and list markers (`- item`) as written. Found in the Phase 5 manual check.
  Search still finds the words; only the stored text is less clean.
- **Fix:** strip emphasis and list markers when chunking is designed (Phase 6), if
  measurements show it matters.

### KI-032: A processing job has no time limit

- **Status:** Open
- **Detail:** the page limit, the 25 MB upload limit and the DOCX size check bound the work,
  but nothing stops a single parse that runs unusually long (for example a PDF crafted to be
  slow to analyse). It would keep one worker thread busy until it finishes.
- **Fix:** a time limit per job in separate worker processes (Phase 15), where a stuck parse
  can be stopped safely; a thread cannot be.

## Bugs

None open.

Fixed in Phase 5, found by Claude's draft tests and review before any code was committed:
an HTML `<title>` outside `<head>` appeared as a paragraph (now removed and used only as the
title; `test_html_title_outside_a_head_is_not_content`), and two equal neighbouring cells in a
Word table were merged into one (now only a truly merged cell is read once;
`test_word_headings_paragraphs_and_tables_in_order`).

Fixed in Phase 4: endpoints read the settings from `.env` (the cached `get_settings()`) instead
of the settings the app was created with, so a test app with a 50 KB upload limit still
accepted a bigger file. Found by the Phase 4 draft tests before any code was committed; fixed
with `get_app_settings` (TD-048) and covered by
`test_bad_uploads_are_refused_and_nothing_is_stored`.

Fixed in Phase 2: deleting a role still in use produced a NOT NULL error instead of a clean
409, because the ORM tried to clear the users' `role_id` itself. Fixed with
`passive_deletes="all"` (TD-028) and covered by `test_role_in_use_cannot_be_deleted`.

## Technical debt

### KI-007: 500 responses have no `X-Request-ID` header

- **Status:** Open (low impact)
- **Detail:** Unhandled exceptions are turned into a 500 response by Starlette's outermost
  `ServerErrorMiddleware`, which runs outside `RequestContextMiddleware`, so the header is not
  added. The `request_id` in the JSON body is still correct, and the access log records the 500.
  Verified 2026-12-05.
- **Fix later:** Catch unhandled exceptions inside the request middleware, or add the header in
  the 500 handler. Revisit in Phase 17 (observability).

### KI-008: `httpx2` logs every outgoing request at INFO

- **Status:** Open
- **Detail:** The `httpx2` logger writes `HTTP Request: GET <full URL> ...` at INFO. Today this
  only appears in tests. Once the backend calls external services (LLM API in Phase 12), full
  URLs could include query parameters with sensitive data.
- **Fix:** Set the `httpx2` and `httpcore2` loggers to WARNING in `configure_logging` before
  the first outgoing HTTP call (Phase 12 at the latest).

### KI-009: `KNOWRIX_DEBUG` is defined but unused

- **Status:** Open (by design for now)
- **Detail:** `Settings.debug` exists, but it is deliberately not passed to `FastAPI(debug=...)`,
  because that would return full tracebacks to clients.
- **Action:** Use it only for safe developer conveniences, or remove it in Phase 20.
