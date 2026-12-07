# Known Issues

Bugs, risks and technical debt. Each item has a status: **Open**, **Mitigated** or **Resolved**.

## Environment and risks

### KI-001: Low free disk space

- **Status:** Open, getting worse
- **Detail:** 33.2 GB free on C: on 2026-11-30, **23.7 GB on 2026-12-07** after Docker and the
  PostgreSQL image (Docker now uses about 4 GB: images 2.2 GB, volumes 1.1 GB, build cache
  0.4 GB, stopped containers 0.3 GB). PyTorch and ML models (Phase 7) will need roughly
  10–20 GB more, and Docker's disk does not shrink automatically. Drives D: and E: each have
  99.9 GB free.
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

## Bugs

None open.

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
