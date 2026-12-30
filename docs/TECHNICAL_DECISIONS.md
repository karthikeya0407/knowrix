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
- **Update (2026-12-20):** the drive changed to D: (TD-069); the reasons above still apply.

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

## TD-010: Single PostgreSQL database for relational, vector and keyword data

- **Date:** 2026-11-29 (Phase 0). Confirmed in Backend Phase 2 (TD-024).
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
- **Superseded by:** TD-095 (renamed Nexora), itself reversed by TD-098 (Knowrix again).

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

## TD-024: PostgreSQL 18 with pgvector in Docker, bound to localhost

- **Date:** 2026-12-05 (Backend Phase 2)
- **Decision:** Image `pgvector/pgvector:pg18` in `docker-compose.yml` (container
  `knowrix-postgres`, named volume `postgres-data`, health check with `pg_isready`). The port
  is published on `127.0.0.1:5432` only. The password comes from the root `.env`
  (`${POSTGRES_PASSWORD:?...}` refuses to start without it).
- **Reason:** Confirms TD-010. Binding to `127.0.0.1` keeps the database off the local network.
  PostgreSQL 18 provides `uuidv7()` natively (TD-027).
- **Note:** `POSTGRES_PASSWORD` only applies when the volume is first created. To change it
  later, use `ALTER USER` (or recreate the empty volume), then update both `.env` files.

## TD-025: Async SQLAlchemy 2.0 with the psycopg 3 driver

- **Date:** 2026-12-05 (Backend Phase 2)
- **Decision:** SQLAlchemy `>=2.0.59,<2.1` in async mode with `psycopg[binary]` 3.3.9
  (`postgresql+psycopg`). Resolves the pending "sync vs async, driver" decision.
- **Alternatives:** asyncpg (rejected: its compiled `pgproto` module is blocked by Smart App
  Control); SQLAlchemy 2.1 (rejected for now: its Cython extension `_collections_cy` is blocked;
  2.0 falls back to pure Python); a sync engine (rejected: FastAPI endpoints are async and
  Phase 12 streams answers).
- **Consequence:** async psycopg cannot run on Windows' default `ProactorEventLoop` (TD-029).
  Revisit 2.1 / asyncpg in the Linux containers (Phase 20). See KNOWN_ISSUES KI-010.

## TD-026: Database URL built from separate settings

- **Date:** 2026-12-05 (Backend Phase 2)
- **Decision:** `KNOWRIX_DATABASE_HOST/PORT/NAME/USER/PASSWORD` (password is a `SecretStr`);
  `build_database_url()` assembles them with `URL.create`. Alembic reads the same settings;
  `alembic.ini` contains no URL.
- **Reason:** `URL.create` escapes special characters in passwords (the real one contains `@`).
  `SecretStr` prints as `**********`. The password lives only in the ignored `.env` files.

## TD-027: UUID v7 primary keys generated by PostgreSQL

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** Every table's `id` is a `UUID` with `server_default uuidv7()`. Resolves the
  pending "UUID vs integer" decision.
- **Alternatives:** integer sequences (rejected: guessable IDs in URLs reveal counts and invite
  enumeration); random UUID v4 (rejected: random order fragments B-tree indexes).
- **Reason:** Not guessable, unique across tables and environments, and ordered by creation
  time, so inserts stay index-friendly. Verified: stored IDs report `version == 7`.

## TD-028: Schema conventions

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** A metadata naming convention for all constraints and indexes; enums stored as
  `VARCHAR(32)` + `CHECK` (`native_enum=False`); `created_at`/`updated_at` set by the database;
  relationships `lazy="raise"`; one-to-many relationships `passive_deletes="all"`.
- **Reason:** Stable, readable constraint names in migrations; adding an enum value does not
  need `ALTER TYPE`; timestamps cannot be forged by clients; no hidden lazy queries in async
  code; delete rules are enforced in one place, the database. See DATABASE_SCHEMA.md.
- **Found by tests:** without `passive_deletes="all"`, deleting a role that users still had
  made the ORM try to set their `role_id` to `NULL` (a confusing NOT NULL error) instead of
  letting the `RESTRICT` rule refuse the delete.

## TD-029: Selector event loop on Windows for async psycopg

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** Code that runs its own event loop uses `asyncio.SelectorEventLoop` on Windows:
  Alembic's `env.py`, the integration tests (`anyio_backend`, `TestClient(backend_options=...)`).
  The server runs either with `--reload` (Uvicorn then uses the selector loop) or with
  `--loop asyncio:SelectorEventLoop`.
- **Reason:** psycopg's async mode does not support `ProactorEventLoop`, Windows' default.
  Linux containers are not affected. See KNOWN_ISSUES KI-011.

## TD-030: Alembic configuration

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** Async template; `env.py` imports `app.models` and takes the URL from settings;
  `script.py.mako` uses Python 3.12 type syntax and imports `pgvector.sqlalchemy`; Ruff formats
  and lints every new migration (`post_write_hooks`, `type = module`). `alembic` is declared
  third-party for import sorting because the `backend/alembic` folder shares its name.
- **Run as:** `uv run python -m alembic ...` (the `alembic.exe` launcher is blocked, TD-016).

## TD-031: One session per request; repositories never commit

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** `get_session` (used as `SessionDep`) opens one `AsyncSession` per request and
  rolls it back if the request raises. Repositories (`app/repositories/`) hold every query,
  `flush` to check database rules immediately, and never `commit`; the caller commits once per
  unit of work. `expire_on_commit=False`. Since Phase 8 the session closes before background
  tasks run (TD-078).
- **Reason:** Master instruction: no business logic in routes, queries only in repositories.
  A failed request can never leave half-written data (tested). Several repository calls can be
  saved or undone together.

## TD-032: Database errors mapped to HTTP status codes

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** `IntegrityError` → `ConflictError` (409) with a message chosen by SQLSTATE
  (`23505` unique, `23503` foreign key, `23001` restrict, `23514` check); the constraint name is
  logged, not returned. `OperationalError`, `InterfaceError` and the pool's `TimeoutError` → 503
  `service_unavailable`, logging only the exception type. Engines use `hide_parameters=True`.
- **Reason:** Clients get a meaningful status without SQL, values or connection details; logs
  never contain query values such as emails or document text.

## TD-033: Integration tests on a separate, migrated database

- **Date:** 2026-12-06 (Backend Phase 2)
- **Decision:** Tests marked `integration` use `knowrix_test`, which is dropped, recreated and
  upgraded with the real Alembic migrations once per test run, then dropped at the end. Each
  test runs inside a transaction that is rolled back. If PostgreSQL is unreachable, these
  tests are skipped. Async tests use the `anyio` pytest plugin (already installed with
  Starlette), so no new test dependency was added.
- **Reason:** Development data is never touched; the migrations themselves are tested;
  tests cannot affect each other; the fast tests still run without Docker.

## TD-034: Argon2id password hashing with argon2-cffi

- **Date:** 2026-12-07 (Backend Phase 3)
- **Decision:** `argon2-cffi` 25.1.0 with its default `PasswordHasher`: Argon2id, 3 passes,
  64 MiB memory, 4 lanes (the RFC 9106 low-memory profile). Every hash carries its own random
  salt. `check_needs_rehash` upgrades old hashes at the next successful login. A cached dummy
  hash is verified when the email is unknown, so response time does not reveal which emails
  have accounts.
- **Alternatives:** bcrypt (rejected: silently uses only the first 72 bytes of a password);
  passlib (rejected: unmaintained); pwdlib (rejected: an extra wrapper around the same library).
- **Measured:** about 80 ms per hash and per check on this laptop (PERFORMANCE_REPORT).
- **Smart App Control:** the compiled `argon2-cffi-bindings` and `cffi` modules were imported
  in a throwaway environment before they were added; both load.

## TD-035: JWT access tokens with PyJWT, HS256, 15 minutes

- **Date:** 2026-12-07 (Backend Phase 3)
- **Decision:** PyJWT 2.15.1. Access tokens are signed with HS256 using
  `KNOWRIX_JWT_SECRET_KEY` and carry `sub` (user ID), `type` (`access`), `iat` and `exp`.
  Decoding accepts **only** the configured algorithm (this blocks `"alg": "none"` tokens),
  requires all four claims and checks the type. Every failure becomes the same 401.
- **Alternatives:** python-jose (rejected: unmaintained); Authlib (rejected: much larger than
  needed); RS256 (not needed while one service both signs and checks tokens; revisit if
  another service must verify them without being able to sign).
- **Reason:** Short-lived tokens can be checked without a database lookup for the signature,
  and a stolen one stops working within 15 minutes.

## TD-036: Rotating refresh tokens stored as hashes, revoked by family

- **Date:** 2026-12-07 (Backend Phase 3). Resolves the pending "token storage and revocation
  strategy".
- **Decision:** Refresh tokens are random opaque strings (`secrets.token_urlsafe(32)`, 256
  bits), valid 7 days. Only their SHA-256 hash is stored, in `refresh_tokens`. Each use
  revokes the token and issues a new pair in the same **family** (rotation). If a revoked token
  is presented again, it is treated as stolen: the whole family is revoked and the event
  `auth.refresh_token_reused` is recorded. Logout revokes the family. The row is locked
  (`SELECT … FOR UPDATE`) while it is checked, so two requests cannot use one token at once.
- **Alternatives:** JWT refresh tokens (rejected: they cannot be revoked without a database
  table anyway); server-side sessions with cookies (deferred: the frontend is built later;
  moving the refresh token into an `HttpOnly` cookie is decided then).
- **Why a plain SHA-256 hash is enough here:** the tokens are 256-bit random values, so they
  cannot be guessed or brute-forced the way passwords can; a slow hash adds nothing.
- **Limit:** access tokens are not revoked; they expire within 15 minutes (KNOWN_ISSUES KI-017).

## TD-037: The JWT secret is required at startup, not by Settings

- **Date:** 2026-12-07 (Backend Phase 3)
- **Decision:** `jwt_secret_key` is a `SecretStr` that may be empty, but if set it must be at
  least 32 characters (validator). `create_app` refuses to start while it is empty, with a
  message naming the variable. The local key was generated on this machine with
  `RandomNumberGenerator.GetHexString(64)` and written straight into `backend/.env`; it was
  checked by length only and never displayed.
- **Reason:** Alembic also builds `Settings()` and needs no tokens, so the setting itself
  cannot be mandatory; the app still fails fast instead of on the first login.

## TD-038: A service layer between endpoints and repositories

- **Date:** 2026-12-07 (Backend Phase 3)
- **Decision:** `app/services/` holds business logic. Endpoints validate input, call one
  service method and return a schema; services decide, call repositories and **commit**;
  repositories only run queries. `AuthService` is the first service.
- **Detail:** a failed login is recorded in the audit log and committed **before** the 401 is
  raised; otherwise the request's rollback would erase the record of the failure.
- **Reason:** Master instruction rule: no business logic in routes, queries only in
  repositories.

## TD-039: Roles seeded by migration, checked on every request

- **Date:** 2026-12-07 (Backend Phase 3)
- **Decision:** Migration `839f67df9b62` inserts the roles `user` and `administrator`. New
  accounts get `user`. `get_current_user` re-reads the user and role from the database on
  every request; `require_role(...)` returns 403 for other roles. 401 responses carry
  `WWW-Authenticate: Bearer`.
- **Reason:** A disabled account or a changed role takes effect on the next request, not when
  the token expires. The extra query is a primary-key lookup.
- **Not yet:** no endpoint or command creates an administrator (KNOWN_ISSUES KI-016).

## TD-040: Login failures look identical to the client

- **Date:** 2026-12-07 (Backend Phase 3)
- **Decision:** Unknown email, wrong password and disabled account all return 401
  "Incorrect email or password." The account status is checked only after the password, and
  unknown emails still spend the time of one password check. The real reason
  (`unknown_email`, `wrong_password`, `inactive_account`) goes only into the audit log.
- **Accepted gap:** registration returns 409 for an email that already has an account, which
  reveals that the account exists (KNOWN_ISSUES KI-020).

## TD-041: python-multipart for file uploads

- **Date:** 2026-12-07 (Backend Phase 4)
- **Decision:** `python-multipart` 0.0.34. FastAPI needs it to read `multipart/form-data`
  requests (`File(...)`, `Form(...)`); without it, file upload endpoints cannot be declared.
- **Smart App Control:** pure Python; installed and imported in a throwaway environment first.
- **Alternatives:** none; FastAPI depends on this package for form data.

## TD-042: Uploaded files on local disk, behind a storage interface

- **Date:** 2026-12-07 (Backend Phase 4). Resolves the pending "file storage location for
  uploads".
- **Decision:** `FileStorage` is a Protocol with `save(key, file)` and `delete(key)`.
  `LocalFileStorage` keeps files in `KNOWRIX_UPLOAD_DIR` (default `backend/uploads`, ignored by
  Git) and is attached as `app.state.storage`; tests pass their own temporary folder to
  `create_app(storage=...)`.
- **Storage keys** are made by the app: `"<document id>/<random 32-hex id><extension>"`. The
  extension comes from the checked file type, never from the client. The key is saved in
  `document_versions.storage_path` and never returned by the API.
- **Defence in depth:** `LocalFileStorage` resolves every key and refuses one that would point
  outside the folder (or at the folder itself), even though keys never come from clients.
- **Whole or nothing:** a file is written under a temporary `.part` name and renamed only when
  complete; on any error the partial file is removed. Disk work runs in a worker thread.
- **Alternatives:** storing files in PostgreSQL (rejected: bloats the database and its
  backups); S3-compatible object storage (deferred to deployment, Phase 20; it only needs a
  second `FileStorage` class).

## TD-043: File type proven by content; the client's Content-Type is ignored

- **Date:** 2026-12-07 (Backend Phase 4)
- **Decision:** Allowed: PDF, DOCX, TXT, Markdown (`.md`, `.markdown`) and HTML (`.html`,
  `.htm`). The type comes from the cleaned file name's extension, and the content must match:
  PDF starts with `%PDF-`; DOCX is a ZIP archive containing `word/document.xml` (only the
  file list is read, nothing is extracted); text types must be valid UTF-8 without NUL bytes.
  A mismatch is 415 `unsupported_file_type`; an empty file is 422 `invalid_file`.
- **File names** are cleaned before use: folder parts removed (`/` and `\`), Unicode NFC,
  control characters removed, at most 255 characters with the extension kept; nothing left
  becomes `upload`. The cleaned name is shown to users but never used on disk (TD-042).
- **Also measured during the check:** size and SHA-256, read in 1 MiB pieces in a worker thread.
- **Alternatives:** trusting the `Content-Type` header (rejected: the client sets it);
  `python-magic` / libmagic (rejected: a native library, a Smart App Control risk, and more
  than five formats need).

## TD-044: Own request size limit, instead of FastAPI's

- **Date:** 2026-12-07 (Backend Phase 4)
- **Decision:** `BodySizeLimitMiddleware` (plain ASGI) refuses any request body larger than
  `KNOWRIX_MAX_UPLOAD_BYTES` + 64 KiB (room for the multipart wrapping). A declared
  `Content-Length` over the limit is refused before anything is read; otherwise bytes are
  counted as they arrive and the request stops at the limit. Both give 413
  `payload_too_large` in the standard error format. A file that fits in the request but is
  over `KNOWRIX_MAX_UPLOAD_BYTES` itself is refused by the file check (also 413).
- **Why not FastAPI's `max_body_size`:** tried in the Phase 4 draft. In FastAPI 0.165 it
  answers with a plain-text "Content Too Large" body, which breaks the rule that every error
  uses the JSON error format.
- **Order:** request ID → CORS → size limit, so even a 413 carries an `X-Request-ID`.

## TD-045: Documents are visible only to their owner; administrators see all

- **Date:** 2026-12-07 (Backend Phase 4)
- **Decision:** Every repository query that finds documents takes `owner_id`.
  `DocumentService` passes the caller's ID, or `None` (any owner) for the `administrator`
  role. Someone else's document answers **404**, the same as a document that does not exist,
  so IDs cannot be used to discover other users' documents.
- **Alternative:** 403 for other users' documents (rejected: it confirms the document exists).
- **Amended 2026-12-30 (KI-109):** answers (`POST /chat`) read only the asker's own documents,
  administrators' too. Another user's document could carry instructions aimed at the model;
  an administrator's question must not hand them to it. Listing and search still see all.
- **Audit:** `document.uploaded`, `document.version_added` (details: version number) and
  `document.deleted` (details: number of versions), each with `target_type = "document"` and
  `target_id`. File names and contents are never written to the audit log.

## TD-046: Versions keep the file type and refuse duplicates

- **Date:** 2026-12-07 (Backend Phase 4)
- **Decision:** `POST /documents/{id}/versions` adds the next version number. The new file must
  have the same type as the document (422 `invalid_file` otherwise), and a file whose SHA-256
  is already stored for that document is 409 `conflict` (the database's unique constraint is
  the last line of defence). The document row is locked (`SELECT … FOR UPDATE`) while the
  number is chosen, so two uploads cannot get the same number. A new version updates
  `original_filename` and sets the status back to `uploaded`.
- **Not done:** duplicates across different documents are allowed on purpose; two users may
  upload the same file.

## TD-047: Database first, files second

- **Date:** 2026-12-07 (Backend Phase 4)
- **Upload:** the file is saved, then the version row and audit event are committed. If
  anything fails after the save, the file is deleted again.
- **Delete:** the rows are deleted and the audit event committed first; the files are removed
  after the commit. A failed file removal is logged as a warning (with the storage key, never
  the file name).
- **Reason:** whatever fails, the worst case is an unused file on disk, never a document whose
  file is missing. Unused files are not cleaned up yet (KNOWN_ISSUES KI-021).

## TD-048: Endpoints read the settings the app was created with

- **Date:** 2026-12-07 (Backend Phase 4)
- **Decision:** `SettingsDep` now uses `get_app_settings(request)`, which returns
  `request.app.state.settings`, instead of the cached global `get_settings()`.
- **Reason:** found by the Phase 4 draft tests: a test app created with a 50 KB upload limit
  still accepted a larger file, because endpoints read `.env` instead of the app's own
  settings. For the real server both are the same object, so nothing changes in production.

## TD-049: Parsing libraries: pdfplumber, python-docx, Beautiful Soup

- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** `pdfplumber` 0.11.11 for PDF (text with positions and font sizes, and ruled
  tables), `python-docx` 1.2.0 for DOCX, `beautifulsoup4` 4.15.0 with Python's own
  `html.parser` for HTML. TXT and Markdown need no library.
- **Smart App Control:** all three (with their compiled dependencies pypdfium2, Pillow,
  cryptography and lxml) were installed in a throwaway environment first; every compiled part
  was imported **and** run on small test files before `uv add`. Licences are MIT, BSD or
  Apache 2.0.
- **Why these:** pdfplumber gives each character's position and size, which the header,
  footer, heading and table rules need (TD-052); it is built on pdfminer.six, which reports
  password-protected files with its own error. `html.parser` is lenient with broken HTML and
  adds no extra compiled parser to the HTML path.
- **Alternatives:** PyMuPDF (rejected: AGPL licence); pypdf (rejected: no table detection
  and less layout detail); `unstructured` (rejected: very large dependency tree for five
  formats).

## TD-050: Extracted text is stored as blocks with provenance

- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** A version's text is stored as ordered **blocks** in the new `document_blocks`
  table: `kind` (`heading`, `paragraph`, `table`), `text`, `page_number` (PDF only),
  `section` (the nearest heading above), and `start_char` / `end_char`. Joining the blocks
  with a blank line gives the version's whole text, and the two numbers point into it
  exactly (tested). `document_versions` gains `text_hash` (SHA-256 of that whole text,
  indexed) and `extracted_metadata` (JSONB: title, author, creation date, block / character /
  word counts, pages without text, removed header and footer lines, `needs_ocr`,
  `duplicate_of`). Migration `5ae1e4bc35c6`.
- **Why:** chunks (Phase 6) and citations (Phase 13) need to know where each piece of text
  came from; blocks keep that without deciding the chunk size now. Processing again replaces
  a version's blocks, so results never mix two runs.
- **Alternative:** one text column per version (rejected: page and section would be lost).

## TD-051: One cleaning function for every format

- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** All extracted text goes through `normalize_text` (`app/ingestion/cleaning.py`):
  Unicode **NFKC** (ligatures such as "ﬁ" and full-width letters become plain letters);
  invisible characters (soft hyphen, zero-width spaces, byte order mark) and control
  characters removed; Windows line endings normalised; spaces collapsed and lines trimmed; at
  most one blank line in a row; a word split by a hyphen at a line end is joined **only** when
  the next line starts with a lowercase letter, so "Anglo-Saxon" and "COVID-19" stay intact.
- **Why NFKC, not NFC:** extracted PDF text often contains ligatures and compatibility
  characters that would not match what a user types in a search. File names keep NFC (TD-043).
- **Effect:** the same text from different files gives the same `text_hash` (tested with a TXT
  and a Markdown file).

## TD-052: PDF reading rules

- **Date:** 2026-12-08 (Backend Phase 5)
- **Headers and footers:** a line in the top or bottom 10% of a page is removed if it is a
  page number ("7", "- 7 -", "Page 7 of 20", "7 / 20") or if it appears on at least half of
  the pages (and at least 3), comparing lowercase text with every number replaced, so
  "Report — page 3" matches on every page. Documents of one or two pages keep all lines.
- **Headings:** a line whose font is at least 15% larger than the document's usual body text
  (median size) and at most 150 characters long.
- **Paragraphs:** a new paragraph starts after a vertical gap of more than 1.5 lines or a
  change of font size; the lines of a paragraph are joined with spaces.
- **Tables:** pdfplumber's table finder (ruled lines); each row becomes `cell | cell`, and the
  table's text is removed from the surrounding paragraphs.
- **Limits:** a PDF with more than `KNOWRIX_INGESTION_MAX_PAGES` pages (default 2000) is
  refused (`too_large`). Password-protected PDFs fail with `encrypted_file`; anything else
  that cannot be read fails with `corrupt_file` (only the error type is logged).
- **Limits of the method:** these are heuristics. Multi-column layouts, tables without ruled
  lines and headings in the body font size are not recognised (KNOWN_ISSUES KI-030).

## TD-053: Word and HTML reading rules

- **Date:** 2026-12-08 (Backend Phase 5)
- **DOCX:** before the file is opened, its ZIP directory is checked: at most 5000 entries and
  at most 200 MB of declared uncompressed data, otherwise `too_large`. This resolves
  KNOWN_ISSUES KI-024. Python's `zipfile` never returns more bytes than an entry declares,
  so a lying entry cannot exceed the check. Paragraphs with a Heading or Title style become
  headings; tables are read in document order; a merged cell (python-docx returns the same
  cell for every column it covers) is read once, while equal neighbouring cells are both kept.
  Page headers and footers are stored separately in DOCX and are not read.
- **HTML:** `head`, `title`, scripts and styles (also `noscript`, `template`), forms,
  buttons, `select`, `nav`, `header`, `footer`, `aside`, `iframe`, `svg` and `canvas` are
  removed before reading; headings, paragraphs,
  list items and tables become blocks; inline tags (bold, links) stay inside their sentence.
  The `<title>` and `<meta name="author">` are saved as metadata; without a title, the first
  heading is used.
- **Text and Markdown:** must be valid UTF-8 (`corrupt_file` otherwise). Text is split into
  paragraphs at blank lines. Markdown gives headings (`#` and underlined), pipe tables and
  code blocks; links and images become their text. Emphasis markers stay (KI-031).

## TD-054: Scanned PDFs are detected now; OCR comes later

- **Date:** 2026-12-08 (Backend Phase 5). **User's decision.**
- **Decision:** a page with no text left after header and footer removal is listed in
  `pages_without_text` and the version is marked `needs_ocr`. A PDF where **every** page is
  like that fails with `needs_ocr` and a message saying OCR is not available yet. A partly
  scanned PDF becomes `ready`, with its readable pages only.
- **Why not OCR now:** OCR needs Tesseract or a similar native program, which would be another
  Smart App Control risk on Windows. It will be added later inside the Linux containers
  (KNOWN_ISSUES KI-029).

## TD-055: Processing runs in the background, inside the server, for now

- **Status:** replaced by TD-086 (Phase 15) for the Celery backend; still how the inline
  backend works.
- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** every upload and new version creates a `processing_jobs` row (`ingestion`,
  `queued`, `attempts = 0`) in the same commit. The endpoint answers 201 and then FastAPI's
  `BackgroundTasks` runs `IngestionRunner.run(job_id)` after the response is sent.
- **One run:** mark the job `running` (one attempt more) and the document `processing`; load
  the file and parse it in a worker thread (`run_in_threadpool`); save the blocks, metadata,
  page count and text hash, or the failure; mark the job `succeeded` or `failed` and the
  document `ready` or `failed`; write an audit event; commit. The runner opens its own
  database sessions, because the request's session is closed by then. It never raises: an
  unexpected error marks the job failed.
- **Locks:** always the document row first, then the job row, in the runner and in the
  service, so they cannot deadlock. A job that is no longer `queued` is not started twice.
- **Newest version decides:** only the newest version's outcome changes the document's
  status; an older version finishing late changes nothing.
- **Why not Celery now:** background workers and Redis are Phase 15. Running in the server is
  enough for one developer and keeps this phase small. Its limits are KNOWN_ISSUES KI-025 to
  KI-027.
- **Alternative:** parsing inside the upload request (rejected: a large PDF takes seconds, see
  PERFORMANCE_REPORT).

## TD-056: Jobs interrupted by a restart are marked failed at startup

- **Status:** inline backend only since Phase 15; with Celery, the workers' sweep finds
  abandoned jobs (TD-086).
- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** at startup, before requests are served, every `queued` or `running` ingestion
  job is marked `failed` ("Processing stopped because the server restarted. Start it again."),
  and its document too if it is the newest version. A restart (including `--reload`) stops
  in-process work, so such jobs would otherwise say "processing" forever.
- **Safety:** limited to 10 seconds; if the database is unreachable the server still starts
  and logs a warning with only the error type. Skipped for the test's fake database.
- **Limit:** correct only while one server process runs (KNOWN_ISSUES KI-026).

## TD-057: Failure reasons are safe to show; logs and audit never contain text

- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** every parser problem is an `IngestionError` with a short code and a message
  written for the document's owner: `corrupt_file`, `encrypted_file`, `too_large`,
  `no_text`, `needs_ocr`, plus `missing_file` and `unexpected` from the runner. The message
  is saved on the job and shown as `processing_error` in `GET /documents/{id}/status`.
- **Logs** record only the exception type and IDs, never exception messages (parser messages
  can quote document text) and never document text.
- **Audit:** `document.processed` (details: version, block count, pages, `needs_ocr`,
  `duplicate`), `document.processing_failed` (version, reason code) and
  `document.processing_requested` (version). Tested to contain no document text.

## TD-058: Duplicate text is pointed out, not refused, and only within one owner

- **Date:** 2026-12-08 (Backend Phase 5)
- **Decision:** after a successful run, the `text_hash` is compared with the owner's other
  documents. A match is recorded as `duplicate_of` (the oldest matching document's ID) in the
  version's metadata and as `duplicate: true` in the audit event. The document is still
  processed and kept.
- **Why only one owner:** comparing with other users' documents would reveal that someone
  else has the same text.
- **Why not refuse:** the same content in two documents can be intended (for example a
  translation project or a renamed copy); Phase 4 already refuses the same **file** twice in
  one document (TD-046).

## TD-059: Processing again and reading the text

- **Date:** 2026-12-08 (Backend Phase 5)
- **`POST /api/v1/documents/{id}/process`:** queues the newest version again and answers
  **202** with the status at that moment. The latest job is reused (so `attempts` counts every
  try); a version without a job (uploaded before Phase 5) gets one. If the job is already
  `queued` or `running`: **409**. Audited as `document.processing_requested`.
- **`GET /api/v1/documents/{id}/content?limit=50&offset=0`:** the newest version's blocks in
  reading order, at most 200 per page, with the version number, page count, metadata and
  total. Only for `ready` documents; otherwise **409** naming the current status.
- Both follow TD-045: another user's document answers 404.

## TD-060: A separate chunking package; every chunk is an exact slice of the text

- **Date:** 2026-12-08 (Backend Phase 6)
- **Decision:** chunking lives in `app/chunking/` with no database or web code: text blocks
  in (`SourceBlock`: kind, text, `start_char`, page, section), chunks out (`TextChunk`). One
  `ChunkingConfig` (strategy, `chunk_size_tokens` 32–8192, `chunk_overlap_tokens` from 0 to
  below the size, `metadata_aware`) drives every strategy, so strategies can be swapped and
  compared on the same input.
- **Provenance:** a chunk is always exactly `whole_text[start_char:end_char]`, where the whole
  text is the version's blocks joined by blank lines (TD-050). So every chunk can be traced
  back to its place, and to its pages (`page_number` = the first page; `metadata.pages` =
  all of them), section and block kinds. Tested for every strategy.
- **Recorded:** `config.describe(counter)` (strategy, sizes, metadata-aware, token counter
  name) is saved in the version's `extracted_metadata.chunking`, so it is always known how a
  version's chunks were made.
- **Why:** the engine can run anywhere (request, background job, later a Celery worker,
  experiments) and be unit-tested without a database (44 tests in 0.2 s).

## TD-061: Four strategies built from one packing step

- **Date:** 2026-12-08 (Backend Phase 6)
- **Units:** each strategy only decides how a block is cut into *units* no bigger than a
  chunk:
  - **fixed:** tokens. Chunks are exactly the size (the last one smaller), cut anywhere.
  - **recursive:** the whole paragraph if it fits; otherwise sentences, then lines, then
    words, going one level finer only for the piece that does not fit.
  - **sentence:** sentences (lines, then words, only for a sentence bigger than a chunk).
  - **semantic:** like sentence, plus marked topic changes (TD-065).
  - Tables: cut between rows in the recursive, sentence and semantic strategies (into tokens
    for fixed); with metadata-awareness a table that fits stays one unit (TD-062).
- **Packing:** units are added to a chunk until the next one would not fit. The next chunk
  starts with the last *whole* units of the previous one, as many as fit in
  `chunk_overlap_tokens`. No overlap is added after a semantic break.
- **Consequence:** overlap is whole sentences (or tokens for fixed), never half a sentence.
  When a sentence is bigger than the overlap, there is none; measured overlap is therefore
  far below the configured share (KNOWN_ISSUES KI-033).
- **Alternatives:** a library such as LangChain's text splitters (rejected: a new dependency
  for about 700 lines of code, no exact character positions for every strategy).

## TD-062: Metadata-aware chunking: sections are never mixed, tables kept whole

- **Date:** 2026-12-08 (Backend Phase 6)
- **Decision:** with `metadata_aware` on, blocks are grouped by section and a chunk never
  crosses a group border. A section made only of headings (for example a title directly
  followed by the first subheading) joins the next group, so a heading is never a chunk on
  its own. A table that
  fits in one chunk is never split; a bigger one is split between rows. Each chunk records
  `section`, `pages` and `block_kinds`. With it off, the whole document is one group.
- **Measured (EXPERIMENT_LOG EXP-D-1):** 0 tables split and 0 chunks mixing sections in every
  metadata-aware run, against 10–43 tables split and 84–228 mixed chunks without. The cost:
  many small chunks where sections are short (28% of chunks under a quarter of the size at
  512 tokens, 68% at 1024; KNOWN_ISSUES KI-038).

## TD-063: Approximate token counting until the embedding model is chosen

- **Date:** 2026-12-08 (Backend Phase 6). **User's decision.**
- **Decision:** chunk sizes are in tokens, counted by a pluggable `TokenCounter`. For now
  `ApproximateTokenCounter` (`approximate-v1`): one token per 6 ASCII letters, per 3 digits,
  per punctuation mark or symbol, and per letter outside ASCII. Spaces are never part of a
  token, so cutting between tokens never splits one. No library; the same result everywhere.
- **Why:** the exact count depends on the embedding model's tokenizer, chosen in Phase 7.
  Installing a tokenizer now would add a dependency (and a Smart App Control test) that may
  be thrown away.
- **Limit:** how close it is to a real tokenizer is not measured (KNOWN_ISSUES KI-034). The
  counter's name is saved with every version's chunks, so chunks counted the old way can be
  found and made again in Phase 7.
- **Measured in Phase 7 (EXP-E-1):** the embedding models' tokenizers count 4.4% fewer
  tokens than `approximate-v1` on the project's docs, so it errs on the safe side. It stays
  the chunking counter; the model's tokenizer counts only the truncated chunks (KI-034).

## TD-064: A rule-based sentence splitter

- **Date:** 2026-12-08 (Backend Phase 6)
- **Decision:** `split_sentences` ends a sentence at `.`, `!` or `?` (with closing quotes or
  brackets) followed by a space, but not after common abbreviations ("e.g.", "Dr.", "No.")
  or single capital initials, and not when the next word starts with a small letter ("3.5"
  is never cut, because no space follows the point); it also cuts at blank lines and before
  list items. It returns character positions, never changed text.
- **Linear time:** it only looks back a fixed 40 characters for the abbreviation test. The
  first draft searched back to the start of the text each time and took more than 120 s on a
  long test text; this was found and fixed before any code was written by the user.
- **Alternatives:** NLTK punkt or spaCy (rejected for now: new dependencies with downloads and
  native parts, for a task where rules work on the project's documents). Revisit if
  sentence ends turn out to matter for retrieval (Phase 8).

## TD-065: Semantic chunking now, against an embedder interface

- **Date:** 2026-12-08 (Backend Phase 6). **User's decision.**
- **Decision:** the semantic strategy is built and tested now against an `Embedder` interface.
  Each border between two sentences is scored by the cosine similarity of the 2 sentences
  before it and the 2 after it. Up to 20% of the borders, least similar first, become chunk
  borders, but never closer than a quarter of the chunk size to another border or to the end
  of the group. Chunks still never exceed the size.
- **Stand-in embedder:** `HashingEmbedder` (bag of words hashed into 256 numbers, stop words
  removed). It needs no library and finds changes in vocabulary, not in meaning
  (KNOWN_ISSUES KI-035). The real embedding model replaces it in Phase 7, and Experiment D is
  run again. **Done in Phase 7** (TD-073): semantic chunking uses the real model; Experiment D
  runs again with search quality in Phase 8.
- **Cost:** about 2.5 times slower than the other strategies (EXP-D-1), still well under a
  second for the whole 74,000-token test corpus.

## TD-066: Default chunking settings: recursive, 512 tokens, 64 overlap, metadata-aware

- **Date:** 2026-12-08 (Backend Phase 6). **User's decision**, provisional.
- **Settings:** `KNOWRIX_CHUNKING_STRATEGY=recursive`, `KNOWRIX_CHUNK_SIZE_TOKENS=512`
  (32–8192), `KNOWRIX_CHUNK_OVERLAP_TOKENS=64` (must be smaller than the size; checked at
  startup), `KNOWRIX_CHUNKING_METADATA_AWARE=true`; all in `.env.example`.
- **Why these (EXP-D-1):** recursive ends 98.8% of chunks at a sentence end; metadata-aware
  splits no tables and mixes no sections; 512 is a common input size for embedding models and
  leaves room for several chunks in a language model's context.
- **Provisional:** the experiment measured the shape of chunks, not search quality. The
  defaults are checked again with Recall@K and MRR when retrieval exists (Phase 8). The token
  counter was checked in Phase 7: 512 approximate tokens are about 490 real ones (EXP-E-1). Changing them applies to documents processed afterwards;
  the saved `chunking` description shows which settings each version used.

## TD-067: Chunks are made in the ingestion job, before the document is ready

- **Date:** 2026-12-08 (Backend Phase 6)
- **Decision:** `IngestionRunner` chunks the text right after reading it, in the same worker
  thread (`_read_and_chunk`), and saves blocks and chunks in the same commit that marks the
  document `ready`. So a `ready` document always has its chunks. A failed run clears the
  version's chunks along with its blocks, so stale chunks never stay behind. Processing again
  replaces them (`ChunkRepository.replace`).
- **Recorded:** `extracted_metadata.chunk_count` and `.chunking` on the version; the
  `document.processed` audit event gains a `chunks` count (counts only, never text).
- **Not changed:** chunking settings are read once per runner; there is no per-document
  setting yet.
- **No migration:** the `chunks` table from Phase 2 already had every column needed
  (content, token count, page, positions, `chunk_metadata`); `alembic check` is clean.
- **Alternatives:** a separate chunking job (rejected for now: one more job state to manage
  for work that takes milliseconds; it can be split off in Phase 15 if needed).

## TD-068: Reading chunks and previewing other settings

- **Date:** 2026-12-08 (Backend Phase 6)
- **`GET /api/v1/documents/{id}/chunks?limit=50&offset=0`:** the newest version's stored
  chunks, at most 200 per page, with the version number, the `chunking` description and the
  total. Only for `ready` documents (409 otherwise). A version processed before Phase 6 has
  `total: 0` and `chunking: null` until it is processed again.
- **`POST /api/v1/documents/{id}/chunks/preview?limit=20&offset=0`:** chunks the stored
  blocks again with the settings in the body (any left out use the defaults), measures them
  and returns the metrics and one page of chunks (at most 100). **Nothing is saved.** POST,
  because the settings are a JSON object; it changes nothing on the server. Bad settings
  (size out of range, overlap not below size, unknown strategy) answer 422.
- **Where the work runs:** the preview's chunking runs in a worker thread of the API process
  (KNOWN_ISSUES KI-036).
- **Rules:** both follow TD-045 (someone else's document answers 404) and share one service
  check for "ready" (`_ready_version`), also used by `/content` now.

## TD-069: Project, uv cache and Docker disk on D:

- **Date:** 2026-12-20 (between Phase 6 and Phase 7)
- **Decision:** Move the repository from `C:\dev\knowrix` to `D:\dev\knowrix`, uv's
  download cache to `D:\uv-cache` (user environment variable `UV_CACHE_DIR`) and Docker
  Desktop's disk image to `D:\DockerDesktop`. Python 3.12 itself stays on C: (small,
  shared).
- **Reason:** C: had 21 GB free and Phase 7 adds PyTorch and models (roughly 10–20 GB,
  KNOWN_ISSUES KI-001); D: had 100 GB free. With the cache and the virtual environment on
  the same drive, uv links files instead of copying them, so large packages are stored
  once.
- **How:** `robocopy` of the whole folder except `backend\.venv` and tool caches (the
  virtual environment holds absolute C: paths, so it was rebuilt with `uv sync` from
  `uv.lock`: same 57 packages); every compiled package was loaded from D: twice without a
  Smart App Control block; a `pg_dumpall` backup was taken before Docker's disk moved.
- **Checked:** the copy is file-for-file identical to C: (apart from the skipped folders);
  221 tests passed from D:; after the disk move the database had the same users and
  documents and Alembic was still at head.
- **Alternatives:** freeing C: only (not enough for Phase 7); moving only Docker's disk
  (packages and models would still fill C:).

## TD-070: Embeddings run on ONNX Runtime (fastembed), not PyTorch

- **Date:** 2026-12-20 (Phase 7)
- **Decision:** run Hugging Face embedding models with **fastembed 0.10** on **ONNX Runtime
  1.32** (CPU). Dependency added: `fastembed` (it brings `onnxruntime`, `tokenizers`,
  `huggingface-hub`, `numpy`; the environment grew by about 140 MB).
- **Reason:** the master instruction names Sentence Transformers, which needs PyTorch. Tested
  first in a throwaway environment (`sentence-transformers 6.3.0`, `torch 2.16.0+cpu`, 891 MB):
  **Smart App Control blocked PyTorch's core library** (`torch._C`: "An Application Control
  policy has blocked this file") on both tries. Smart App Control stays on (security rule), so
  PyTorch cannot run on this machine. fastembed runs the same models from ONNX exports;
  `onnxruntime`, `tokenizers` and `fastembed` loaded on both tries, in the throwaway
  environment and in the project. fastembed also offers cross-encoder rerankers (Phase 11).
- **Alternatives:** sentence-transformers (blocked, above); plain `onnxruntime` +
  `tokenizers` with our own pooling (more code to get right per model); a hosted embedding API
  (costs money, sends document text out, needs a key).
- **CPU, not GPU:** `onnxruntime-gpu` would need the CUDA libraries (several GB) and another
  Smart App Control test; CPU speed was measured instead (EXP-E-1) and is enough for now. The
  pending decision "CPU vs GPU for embeddings" is decided: **CPU**.

## TD-071: One `embeddings` table for every model; one partial HNSW index per model

- **Date:** 2026-12-20 (Phase 7)
- **Decision:** keep the Phase 2 table (`chunk_id`, `model_name`, `model_version`,
  `dimensions`, `embedding vector` of any size, unique per chunk and model version, check that
  the vector has `dimensions` values). Each model gets a **partial expression HNSW index**:
  `USING hnsw ((embedding::vector(N)) vector_cosine_ops) WHERE model_name = '…'`, created by a
  migration. Migration `72fe9ed984fc` adds it for `BAAI/bge-small-en-v1.5` (N = 384, pgvector's
  default `m = 16`, `ef_construction = 64`) and a B-tree index on (`model_name`,
  `model_version`). `app/embeddings/indexing.py` builds the index SQL and the matching search
  expression; a test checks the migration's SQL against it. Alembic's autogenerate ignores
  these indexes (`include_object` in `env.py`), because SQLAlchemy models cannot describe them.
- **Reason:** HNSW needs one fixed size, but different models make different sizes. A table
  per model would mean new tables, models and queries for every model; one table with a
  partial index per model keeps everything else unchanged when a model is added. Searches
  write the model condition as literal values (`literal_execute`), because PostgreSQL can use
  a partial index only when it sees the value at planning time.
- **Measured (PERFORMANCE_REPORT, Phase 7):** on 20,000 synthetic 384-dimension vectors in
  overlapping clusters, HNSW (`m = 16`, `ef_construction = 64`, `ef_search = 40`) found 100% of
  the exact top 10 at 0.62 ms p50 / 0.86 ms p95, against 7.9 ms for exact search; IVFFlat (141
  lists) was faster with 1 probe (0.09 ms) but found only 85–92%, and 97.6% with 10 probes at
  0.55 ms. Building took 4.6 s (HNSW) and 0.9 s (IVFFlat). With sorting disabled the planner
  uses the index for the real search query (test
  `test_vector_index_exists_and_is_used_for_the_default_model`); with very few rows it rightly
  prefers sorting (KNOWN_ISSUES KI-040).
- **Alternatives:** IVFFlat (lower recall at the same speed above, and it must be built after
  the data exists, because its lists are learned from the rows; HNSW works from an empty
  table); a fixed `vector(384)` column (a model change would need a table rewrite); a table
  per model.

## TD-072: Default embedding model `BAAI/bge-small-en-v1.5`

- **Date:** 2026-12-20 (Phase 7)
- **Decision:** default `KNOWRIX_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5` (384 dimensions,
  512-token input limit, MIT licence, 67 MB quantized ONNX file). Settings:
  `KNOWRIX_EMBEDDING_PROVIDER` (`fastembed`, or `hashing` for tests), `_MODEL`, `_BATCH_SIZE`
  (32), `_CACHE_DIR` (`.models`, ignored by Git), `_THREADS` (unset = ONNX Runtime decides).
- **Reason (EXP-E-1, 399 chunks of the project's docs):** its 512-token limit fits the
  512-token chunks (2 of 399 chunks exceed it); `all-MiniLM-L6-v2` is 3× faster but cuts off
  146 of 399 chunks (limit 256); `bge-base-en-v1.5` is 3× slower with twice the storage
  (768 dimensions); `snowflake-arctic-embed-s` has the same size and speed. Which of these
  finds the right chunks best is **not measured yet** (Experiment E part 2, Phase 8, with a
  question set); the default may change then.
- **Model files:** downloaded from Hugging Face on first use (by fastembed from the
  `Qdrant/bge-small-en-v1.5-onnx-Q` repository). Hugging Face telemetry and its Windows symlink
  warning are switched off in `app/embeddings/fastembed_model.py`.

## TD-073: Chunks are embedded in the ingestion job; a document is ready only with vectors

- **Date:** 2026-12-20 (Phase 7)
- **Decision:** after chunking, the same background run embeds every chunk (in the worker
  thread), checks the vectors (`validation.validate_vectors`: one per chunk, the model's size,
  no NaN or infinity, not all zeros) and scales them to length 1, then saves chunks and vectors
  in one transaction. If the model cannot be loaded or its vectors fail the checks, the job
  fails with `embedding_failed` and nothing half-done is kept. The version records
  `extracted_metadata.embedding` (model, version, dimensions, chunks, truncated) and the audit
  event `document.processed` gets `embedded`. The semantic chunking strategy (and its preview)
  now uses the same model (KNOWN_ISSUES KI-035).
- **Reason:** search must never see a ready document with missing vectors ("generated and
  stored consistently"). One model instance per process (`app.state.embedder`, loaded on first
  use behind a lock) avoids loading it per request.
- **Alternatives:** a separate embedding job (`JobType.EMBEDDING` exists): more states for the
  same result until Phase 15 moves processing to Celery workers; embedding on the event loop
  (would block every request for seconds).

## TD-074: Embedding versions and model replacement

- **Date:** 2026-12-20 (Phase 7)
- **Decision:** a vector's version is (`model_name`, `model_version`, `dimensions`), where
  `model_version` is the **revision of the downloaded Hugging Face snapshot** (40-character
  commit hash), so a silently updated model is a new version. Search uses only vectors of the
  current version. Replacing the model: change `KNOWRIX_EMBEDDING_MODEL`, add a migration with
  its HNSW index (TD-071), run `uv run python -m app.embeddings.backfill` (embeds the newest
  version of every ready document that lacks the current model's vectors, one document per
  transaction, audited as `document.embedded`), then `--prune` to delete other models'
  vectors. `GET /documents/{id}/embeddings` shows the progress (`complete`).
- **Reason:** "support model replacement without rewriting the application": no code change,
  old vectors keep working until the new ones exist, and every vector says which model made it.
- **Alternatives:** re-processing every document (re-reads every file; slower and needs the
  files); deleting old vectors immediately (search would be empty until the backfill ends).

## TD-075: Dense retrieval as a separate service behind `POST /search`

- **Date:** 2026-12-20 (Phase 8)
- **Decision:** `app/retrieval/` holds retrieval without web code: `DenseRetriever` embeds
  the question in a worker thread (with the same model and version as the chunks), checks
  the vector, and calls `EmbeddingRepository.nearest` (HNSW, owner and metadata filters,
  newest version of ready documents). Every retriever returns the same `RetrievedChunk`
  (rank, score (0–1 for dense; since Phase 9 each retriever keeps its own scale, TD-080), chunk, document, version, positions, pages, section), so Phase 9 (sparse),
  10 (hybrid) and 11 (reranking) plug in beside it. `SearchService` applies the visibility
  rule (TD-045) and turns a model failure into 503; `POST /search` is a thin endpoint.
  Settings: `KNOWRIX_SEARCH_DEFAULT_TOP_K` (10), `KNOWRIX_SEARCH_HNSW_EF_SEARCH` (unset =
  pgvector's 40), `KNOWRIX_EMBEDDING_QUERY_PREFIX` (TD-077).
- **Score:** cosine similarity (1 − cosine distance), kept within 0–1. It orders results for
  one question; it is not calibrated across questions or models, so `min_score` is an
  optional filter, not a default (KNOWN_ISSUES KI-047).
- **Privacy:** the question text is never logged or audited; logs get counts and timings.
- **Alternatives:** searching in the endpoint (mixes web and retrieval code, cannot be
  reused by hybrid search); a separate vector database (another service to run and secure,
  while pgvector already holds the vectors next to the access rules).

## TD-076: Retrieval is evaluated against evidence passages, not chunk IDs

- **Date:** 2026-12-20 (Phase 8)
- **Decision:** the question set (`backend/evaluation/datasets/knowrix_docs_v1.json`, 45
  questions about the project's documentation at commit `f0aabfe`, written by Claude, each
  paraphrased) marks every answer as an **exact quote** in a file (73 passages; a question
  may have several where the docs repeat a fact). The quotes are located in each document's
  extracted text; a result is relevant when it covers at least half of a passage
  (`app/retrieval/evaluation.py`). Metrics (`app/retrieval/metrics.py`): Recall@K (share of
  passages covered by the top K), Precision@K (share of the top K covering a passage), MRR,
  and NDCG@K (a gain where a passage is covered for the first time). A test checks that
  every quote is in the pinned corpus exactly once.
- **Reason:** relevance by chunk ID would tie the questions to one chunking; with passages,
  models, query prefixes and chunk settings are compared on the same questions.
- **Limits:** see KNOWN_ISSUES KI-046 (one author, one small corpus, missed passages).
- **Alternatives:** relevance labels per chunk (redone for every chunking); generated
  questions from a language model (Phase 14 may add them; needs a paid model now); Ragas
  context metrics (need an LLM judge; Phase 14).

## TD-077: No query prefix for bge-small; the prefix follows the model

- **Date:** 2026-12-20 (Phase 8)
- **Decision:** `KNOWRIX_EMBEDDING_QUERY_PREFIX` stays empty for the default model. The
  setting puts a fixed text before every search question (never before chunks) and exists
  because some models are trained with an instruction: snowflake-arctic-embed-s found 36% of
  the evidence in its top 10 without its prefix and 78% with it (EXPERIMENT_LOG EXP-E-2).
  Whoever changes `KNOWRIX_EMBEDDING_MODEL` must set the model's own prefix.
- **Reason:** for bge-small the recommended instruction changed recall in both directions
  (+2 points at 3 and 5 results, −4 at 10, equal MRR), within the noise of 45 questions;
  without a measured gain the simpler setting stays.
- **Alternatives:** BGE's instruction by default (no measured gain); a prefix table per model
  in code (hides the setting; models change rarely, and EXP-E-2 documents the known ones).

## TD-078: Request sessions close before background tasks start

- **Date:** 2026-12-20 (Phase 8)
- **Decision:** `SessionDep` uses `Depends(get_session, scope="function")`. The session
  closes, and its connection returns to the pool, as soon as the endpoint has returned and
  its response is built; the response is then sent and background tasks (document
  processing, TD-055) run with sessions of their own.
- **Reason:** with the default (`scope="request"`), FastAPI 0.165 closes yield dependencies
  only after the response **and its background tasks** are done. Every upload then held a
  connection for its whole processing run, and a burst of 15 uploads exhausted the pool
  (KNOWN_ISSUES, Bugs, fixed in Phase 8). Endpoints already build their responses inside the
  function scope, so nothing else changes; all 279 tests pass, and a regression test checks
  that no connection is checked out when background work starts.
- **Alternatives:** a larger pool (only moves the limit); closing the session by hand in each
  endpoint that starts background work (easy to forget); starting processing with
  `asyncio.create_task` (loses the test client's wait for background tasks; the job queue of
  Phase 15 replaces in-process background work anyway).

## TD-079: Keyword search with PostgreSQL full-text search and BM25 computed in SQL

- **Date:** 2026-12-20 (Phase 9)
- **Decision:** a stored generated column `chunks.search_vector` (`tsvector`) with a GIN
  index (migration `1e74b5a864ca`). Two SQL functions decide the words, used both for chunks
  and for questions: `knowrix_search_vector(text)` = the `english` configuration (stemming,
  stop words removed) **plus whole identifiers** from `knowrix_identifiers(text)` (letters and
  digits joined by `_ . / : -` written without the joiners: `TD-075` → `td075`,
  `KNOWRIX_MAX_UPLOAD_BYTES` → `knowrixmaxuploadbytes`). A chunk matches when it contains
  **any** of the question's words; words in double quotes must also appear as that exact
  phrase (`phraseto_tsquery`). Matches are ranked by **BM25** (k1 1.2, b 0.75,
  `KNOWRIX_SEARCH_BM25_K1` / `_B`) computed in SQL from the stored vectors
  (`app/repositories/text_search.py`): document frequency, chunk count and average length
  come from **the caller's own searchable chunks**, so other users' documents never change a
  score. `SparseRetriever` returns the shared `RetrievedChunk`; `POST /search` takes
  `"retriever": "sparse"` (TD-080).
- **Measured (EXPERIMENT_LOG EXP-A-1):** on 45 paraphrased and 25 keyword questions:
  requiring every word (AND, `websearch_to_tsquery`) found nothing for 39 of 45 questions;
  PostgreSQL's `ts_rank_cd` (no word rarity) reached MRR 0.29 / 0.50 against BM25's 0.44 /
  0.85; the identifiers raised keyword MRR from 0.75 to 0.85 at no cost on paraphrased
  questions; `simple` (no stemming) was slightly better on paraphrased questions and clearly
  worse on keywords. Standard BM25 parameters were kept: other values moved results both
  ways, and tuning on 70 questions would fit the test set.
- **Why SQL and not an extension:** no BM25 extension is in the `pgvector/pgvector:pg18`
  image (checked: only `pg_trgm`, `unaccent`, `citext`, `vector`); real BM25 indexes such as
  ParadeDB `pg_search` need a custom image, reconsidered with the Docker images (Phase 19)
  because the SQL version reads every matched chunk (KNOWN_ISSUES KI-048).
- **Alternatives:** `ts_rank` / `ts_rank_cd` (no word rarity, measured worse); a separate
  search engine such as Elasticsearch or OpenSearch (another service to run, secure and keep
  in sync with the access rules); trigram similarity (`pg_trgm`, for typos, not ranking).

## TD-080: One search endpoint with a retriever choice; scores keep their own scale

- **Date:** 2026-12-20 (Phase 9)
- **Decision:** `POST /search` takes `"retriever": "dense"` (default, unchanged for existing
  callers) or `"sparse"`; the response names the retriever, the model (dense) or the ranking
  and its parameters (sparse), and step timings. Each retriever keeps its own score scale:
  cosine similarity 0–1 for dense, a BM25 score of 0 or more for sparse. `min_score` is
  accepted only with dense search (422 otherwise), because a BM25 score has no fixed scale.
  Phase 10 adds `POST /search/hybrid`, which fuses by rank (RRF) and needs no common scale.
- **Alternatives:** a separate endpoint per retriever (duplicated validation and filters);
  squeezing BM25 into 0–1 (by the best result: the top result would always look perfect;
  by a fixed formula: an arbitrary curve that looks like a probability and is not one).

## TD-081: Hybrid search runs both retrievers concurrently and fuses them with RRF

- **Date:** 2026-12-20 (Phase 10)
- **Decision:** `POST /search/hybrid` (the master instruction's endpoint) runs dense and
  sparse search **at the same time**, each in its own database session from the app's
  session factory (one session cannot run two queries at once), and fuses their results with
  `app/retrieval/fusion.py`:
  - **Reciprocal Rank Fusion** by default: score = Σ weight / (k + rank), **k = 60**, each
    retriever contributing its best **20** chunks (at least `top_k`), weights 1 : 1. It uses
    ranks only, so dense cosine similarity and BM25 never need a common scale (TD-080).
  - **Weighted scores** as an option: each list min-max normalised to 0–1, then a weighted
    sum.
  - Duplicates become one result; each result lists where each retriever placed it
    (`sources`: rank and that retriever's own score). Ties go to the better single rank,
    then the chunk ID, so the order is deterministic. A retriever with weight 0 is not run.
  - Defaults come from `KNOWRIX_SEARCH_HYBRID_*` and `KNOWRIX_SEARCH_RRF_K`; a request can
    override each one (`fusion`).
  - Permissions: both retrievers apply the same visibility rule and filters
    (`search_scope`), so fusion only sees chunks the caller may read.
  - If the embedding model cannot be loaded, hybrid search answers 503 like dense search,
    instead of silently returning keyword results under the hybrid name.
- **Measured (EXPERIMENT_LOG EXP-B-1, EXP-G-1):** over all 70 questions, recall@10 0.800
  (dense) / 0.779 (sparse) → **0.888** (RRF 60, 20 each), MRR 0.571 / 0.586 → 0.629. The RRF
  constant hardly mattered (10–100 gave the same results at 10 and 20 candidates); 50
  candidates found more paraphrased evidence but less keyword evidence; min-max weighting
  0.5 : 0.5 with 50 each scored marginally higher (0.912 / 0.637), within the noise of 70
  questions, and depends on score scales that differ between retrievers and questions;
  0.7 : 0.3 gave the best MRR (0.678) but lost keyword recall. Standard RRF was kept.
- **Alternatives:** running the retrievers one after the other in one session (simpler,
  measured slower: the parallel step took 26–32 ms against 32–38 ms for both alone);
  convex combination as the default (see above); learned fusion (needs training data,
  Phase 14 at the earliest); falling back to one retriever on failure (hides outages).

## TD-082: Reranking with a local int8 cross-encoder over the top 10 hybrid candidates

- **Date:** 2026-12-21 (Phase 11)
- **Decision:** `POST /search/retrieve` is the retrieval step answers will use: hybrid
  search (TD-081) generates candidates, a cross-encoder scores the first **10** (question and
  chunk read together, in a worker thread), the candidates are sorted by that score (ties
  keep the fused order) and the top K returned, each with its dense, sparse and fused places
  in `sources`. The model is **`knowrix/ms-marco-MiniLM-L-6-v2-int8`**: the int8-quantized
  ONNX file that the Xenova repository publishes for ms-marco MiniLM-L-6-v2 (Apache-2.0),
  registered with fastembed (`app/retrieval/rerank.py`), downloaded once from Hugging Face
  into `KNOWRIX_EMBEDDING_CACHE_DIR`, loaded on first use behind a lock. Settings:
  `KNOWRIX_RERANK_ENABLED`, `_MODEL`, `_CANDIDATES`, `_MAX_TOKENS` (512), `_THREADS`; a
  request may switch reranking off or change the candidate count, never the model. A model
  that cannot be loaded or run gives 503 (no silent fallback).
- **Measured (EXPERIMENT_LOG EXP-C-1, EXP-H-1):** over all 70 questions, hybrid MRR 0.629 →
  **0.674** (recall@1 0.350 → 0.398) at **378 ms p50** for 10 candidates on the development
  laptop; 20 candidates 0.677 at 673 ms. MiniLM-L-12 scored best (0.695–0.698) but took
  1.2–2.2 s; its int8 file 0.681–0.685 at 0.8–1.3 s; bge-reranker-base was worse (0.658–0.669)
  at 4–7 s; jina-v1-tiny was best on keywords (MRR 0.81) and below hybrid on paraphrased
  questions. The int8 files cost almost nothing in quality and halve the time. End to end:
  MRR 0.594 → 0.629 (paraphrased) and 0.690 → 0.736 (keywords), 389 ms p50 per search.
- **Why the reranker is separate from `/search/hybrid`:** interactive search stays fast
  (31 ms); the 0.35 s reranking is spent where it pays off, before an answer is generated
  (Phase 12, where the LLM takes seconds anyway).
- **Alternatives:** MiniLM-L-12 (better by 0.02 MRR, 3× slower: reconsider on faster
  hardware, KNOWN_ISSUES KI-054); bge-reranker-base or bge-reranker-v2-m3 (1 GB / 0.6 GB,
  seconds per question on this CPU; v2-m3's run was stopped unfinished); jina-reranker-v2
  (non-commercial licence, not tested); a hosted reranking API (costs money and sends
  document text to a third party; the user's choice, not needed now).

## TD-083: Answers through Claude's Citations API, checked again before they are shown

- **Date:** 2026-12-21 (Phase 12)
- **Decision (provider):** Claude (the user's choice, 2026-12-21) through the official
  `anthropic` Python SDK 2.23 (PyPI; its compiled `jiter` part was run under Smart App Control
  before use), default model **`claude-opus-5-5`**, effort `medium`, `max_tokens` 16,000,
  always streamed (the final message is assembled by the SDK), the SDK's retries (2) and a
  120 s timeout. Server-side refusal fallback is on (`fallbacks: "default"`, beta
  `server-side-fallback-2026-07-01`): if Claude's safety filters decline, the API reruns the
  request on a fallback model and the answer says so. All of it is configurable
  (`KNOWRIX_LLM_*`); `LLMProvider` is an interface, with `AnthropicProvider` and a
  deterministic `FakeLLMProvider` for tests and keyless development.
- **Decision (context):** `POST /search/retrieve`'s pipeline (TD-082) gives the 8 best
  chunks; `select_context` drops repeats and chunks overlapping a chosen one by more than half,
  keeps the reranker's order (best first) and stays within 3,000 approximate tokens.
- **Decision (grounding):** each chunk is sent as its own plain-text `document` with
  `citations: {enabled: true}`, so Claude cites exact sentences and the API returns, for each
  citation, the chunk and the character range; adding the chunk's start gives the position in
  the document version's text. The system prompt (`answer-v1`, stored with every answer) keeps
  the model to the documents, gives a fixed sentence for "not found", and tells it to treat
  document text as data, not instructions. Structured JSON output was not used: the API
  refuses it together with citations.
- **Decision (checking):** every citation is verified again (document in range, characters
  inside the chunk, text equal to the quote); failures are dropped and counted. The answer is
  split into the model's text blocks; an uncited block of 8 words or more is an unsupported
  claim. Status: `answered`, `partially_supported`, `unverified` (no valid citation),
  `not_found`, `refused`. Unsupported text is marked (`segments[].supported: false`,
  `uncertainty.unsupported_segments`), never presented as verified. With no retrieved chunk the
  model is not called.
- **Decision (storage and cost):** questions, answers (tokens, cache tokens, cost in USD from
  `KNOWRIX_LLM_PRICES`, stop reason, metadata) and citations (quote, chunk, positions) are
  saved; conversations belong to their owner only (administrators included: chats are
  private). Follow-ups get the last 3 exchanges as plain text.
- **Credentials:** never in code or Git: the SDK finds `ANTHROPIC_API_KEY` or an `ant auth
  login` profile, or `KNOWRIX_ANTHROPIC_API_KEY` in the ignored `backend/.env`
  (`backend/scripts/set_anthropic_key.ps1` writes it from a hidden prompt). Without
  credentials the SDK refuses locally before sending anything; the answer is a 503 and the log
  names the missing credentials.
- **Not yet verified:** no answer from the real model yet (no key on 2026-12-21, KNOWN_ISSUES
  KI-057); Experiment I (context budgets) waits for it.
- **Alternatives:** JSON answers with quotes checked by us (structured output, but citations
  are then only as reliable as our matching); custom-content documents (whole-chunk
  citations, coarser); LangChain or similar frameworks (more dependencies, less control over
  citations and errors); a local open model (much weaker at grounded answers, slow on this
  CPU, and Smart App Control risks).

## TD-084: Abstention from measured evidence, before and after the model

- **Date:** 2026-12-22 (Phase 13)
- **Decision (before the model):** the best retrieved chunk's cross-encoder score decides how
  strong the evidence is, with cut-offs per reranking model
  (`KNOWRIX_EVIDENCE_THRESHOLDS`; int8 MiniLM-L-6: `abstain_below` −4, `weak_below` −1). Below
  −4 the model is not asked. From −4 to −1 it is not asked either if a content word of the
  question occurs in none of the documents the caller may search; otherwise the answer is
  given and marked as weakly supported. A reranker without cut-offs is `unmeasured` and never
  withholds an answer.
- **Decision (after the model):** an answer without a single valid citation is replaced by the
  "not found" sentence and a reason; the draft stays in `messages.generation_metadata`, never
  in a response. Partly cited answers are still shown with their uncited parts marked (TD-083).
  Every abstention has a `reason`: `no_results`, `low_relevance`, `unknown_terms`,
  `model_not_found`, `no_valid_citations`, `refused`.
- **Decision (conflicts):** sentences of different documents that share most of their content
  words are compared; different amounts of the same unit, or one being negated, is reported as
  "may disagree", with both sentences and the newer source. No model is involved. The prompt
  (`answer-v2`) also gives each document's upload date and asks Claude to name the newer one.
- **Decision (outdated information):** search already reads only each document's newest version.
  In addition, sources older than `KNOWRIX_CHAT_STALE_AFTER_DAYS` (365) are marked `stale`, and
  the citations of saved answers say whether their source is `current`, `superseded` or
  `deleted`. Each citation keeps the sentence around its quote (`passage`, migration
  `9c12ae2e48ac`).
- **Why:** the master instruction forbids relying on the model's own confidence. The score is
  local, free and measurable (EXPERIMENT_LOG EXP-J-1): on held-out questions it stops 83% of
  unanswerable questions and wrongly stops 6% of answerable ones, and each stopped question
  also saves a paid model call.
- **Alternatives:** the share of question words found in the context as a second cut-off
  (rejected: it stops as many unanswerable questions as the chosen rule, 87%, but twice as
  many answerable ones, 9% against 4%, because paraphrased questions often miss words); asking the model to rate the evidence (self-reported, costs a call); a language
  inference model for conflicts (more accurate, another model to run on this CPU; KI-063).

## TD-085: An evaluation backend of our own, with Ragas's definitions and Claude as judge

- **Date:** 2026-12-22 (Phase 14)
- **Decision (datasets):** golden datasets are stored in `evaluation_datasets` as frozen
  versions. A version is identified by a SHA-256 of its questions: sending the same questions
  again returns the existing version, and any change makes the next version. Each question
  says whether it is answerable; evidence is exact quotes from named files, located in the
  documents' text, so relevance does not depend on chunking (TD-076).
- **Decision (runs):** `POST /evaluation/run` checks that every quote occurs exactly once in
  the caller's own ready documents, queues one run (only one at a time, a database lock), and
  runs it in the background, one session per question. Each question's result is stored at
  once in `evaluation_results` (metrics, what was found, answered and cited). The run stores
  everything that decides its results: settings, models, prompt and judge versions, the code
  commit, and the documents with a fingerprint. Answer runs go through the same code as
  `POST /chat` (`AnswerEngine`, extracted from the chat service), so an evaluation measures
  what users get. Runs are for administrators only: they can spend money and read any stored
  answer.
- **Decision (metrics):** retrieval: Recall@K, Precision@K, MRR, NDCG@K (Phase 8 code).
  Answers, without a model: context precision and context recall (against the marked
  evidence), citation validity, citation correctness (cited quotes that match the evidence),
  citation coverage, abstention accuracy. With the judge (`judge: true`): faithfulness
  (supported claims / claims), answer relevance (mean cosine similarity between the question
  and questions generated from the answer) and citation support, from one structured-output
  call per answer (`judge-v1`). A metric that does not apply to a question is left out of its
  mean, never counted as 0.
- **Decision (comparison):** `GET /evaluation/compare` compares two runs question by question:
  mean difference, a 95% confidence interval from a paired bootstrap (5,000 draws, fixed seed)
  and a verdict (`improved` / `regressed` only when the interval excludes 0, `too_few_questions`
  under 10). It also lists the settings that differ and warns when the documents differ or a
  stand-in model was used.
- **Decision (cost):** a run that uses a paid model must state `max_cost_usd`, at most
  `KNOWRIX_EVALUATION_MAX_COST_USD` (5). The first question runs alone to learn the cost; the
  next ones start only while the average says they fit. Runs with stand-in models are marked
  `simulated`.
- **Why:** the master instruction asks for a reproducible evaluation backend and "Ragas where
  suitable". Ragas 0.4.4 would add 57 packages (LangChain, the OpenAI client, pandas, pyarrow,
  `datasets`), needs a LangChain wrapper to use Claude, and its context recall compares with a
  written reference answer, which these datasets do not have: they mark the evidence itself,
  which measures context recall exactly, without a model. Its definitions are kept, so the
  numbers mean what the Ragas documentation says.
- **Alternatives:** Ragas itself (above); scoring in experiment scripts only, as in Phases 8 to
  13 (not stored, not comparable, not reachable from the API); a judge with a numeric 1–5 score
  (less reproducible than claims checked one by one); comparing means without intervals
  (cannot tell a change from noise on 100 questions).

## TD-086: Background jobs in Celery workers, with the database as the source of truth

- **Date:** 2026-12-22 (Phase 15). Replaces TD-055 and TD-056 for the Celery backend (the
  default); they still describe the inline backend.
- **Decision (queue):** Redis 7 (official image) in `docker-compose.yml`, published on
  127.0.0.1 only, with a password (`REDIS_PASSWORD`, only in `.env`) and the append-only file,
  so queued messages survive a restart. Celery 5.7 with Redis as broker and no result store:
  every status lives in PostgreSQL. One queue per kind: `ingestion`, `embedding`,
  `evaluation`, so a long evaluation run never holds up documents.
- **Decision (worker):** `uv run python -m celery -A app.worker worker --pool threads
  --concurrency 2`. Celery's default `prefork` pool does not run on Windows. Each worker
  process runs one asyncio event loop in a thread of its own, holding the database pool and
  the models (loaded once); Celery's threads hand each job to that loop and wait.
- **Decision (two jobs per version):** `ingestion` reads and chunks the text and saves blocks
  and chunks, then queues `embedding`, which makes the vectors and makes the document `ready`.
  Each is tried again on its own: an embedding failure does not parse the file again. A job
  that finally fails removes the version's chunks and blocks, so nothing half-done is kept.
- **Decision (reliability):** a job row (`queued`) exists before its message is sent; the
  message carries only the id. A worker claims the job under row locks (document, then job)
  and skips one that is finished, not yet due, or running with a recent heartbeat, so a
  duplicate message is harmless. Messages are acknowledged after the job
  (`task_acks_late`, `task_reject_on_worker_lost`, prefetch 1). A running job writes a
  heartbeat every 15 s; one silent for 120 s is abandoned and taken over by the next worker
  that gets it. Every worker sweeps at startup and every 60 s: abandoned jobs and jobs queued
  but not started for 10 minutes are sent again; evaluation runs with a stopped heartbeat are
  closed as failed, keeping the questions measured.
- **Decision (retries and dead letters):** a temporary failure (`embedding_failed`,
  `unexpected`, `interrupted`) is tried again after 30 s × 4^(tries − 1), three tries in all
  (`KNOWRIX_JOB_*`); a file that cannot be read fails at once. A job given up on after a
  temporary failure gets `dead_lettered_at`; administrators list such jobs and start them again
  (`GET /jobs?dead_letters=true`, `POST /jobs/{id}/retry`). Starting again, by the owner or an
  administrator, makes a new job with its own tries; the failed ones stay as history.
- **Decision (clean-up):** the same worker loop deletes, hourly, refresh tokens expired over a
  day ago (KI-018) and stored files no version uses, with the app's own names and older than a
  day (KI-021).
- **Decision (inline backend):** `KNOWRIX_TASK_BACKEND=inline` keeps running jobs inside the
  API after the response (tests, quick trials), without retries; only then does startup mark
  unfinished jobs failed.
- **Why:** the master instruction asks for Redis, Celery, retries, dead letters, idempotent
  processing and worker monitoring. Parsing and embedding no longer share the API's CPU and
  memory (KI-027, KI-042), a restart of the API stops nothing (KI-025, KI-026), and keeping the
  state in PostgreSQL means a lost Redis message delays a job but never loses or doubles it.
- **Alternatives:** a dead-letter queue in Redis (state split over two stores; a column can be
  queried and survives losing Redis); Celery's own `self.retry` (the wait would be invisible to
  the API; `next_attempt_at` shows it); Celery beat for the sweep (one more process to run);
  RQ, Dramatiq or arq (the master instruction names Celery); Celery's time limits (they need
  signals that Windows does not have, KI-032).

## TD-087: Caching in Redis: question vectors, search results and answers

- **Date:** 2026-12-22 (Phase 16)
- **Decision (what):** three caches, measured to matter (EXPERIMENT_LOG EXP-L-1):
  - **question vectors**: key = model name, exact version (files revision), dimensions and a
    hash of the query prefix and question; kept a week (a vector never changes for a model
    version, so it needs no invalidation). float32 bytes.
  - **search results** (dense, sparse, hybrid, reranked, and the retrieval step of answers):
    key = scope (the user, or every document for administrators), a fingerprint of the
    searched documents, and a hash of the question and of every request and server setting
    that changes the result (top K, filters, fusion, reranking, models, BM25, HNSW); kept 10
    minutes. JSON.
  - **answers**: key = the user and a hash of the whole model request (provider, model,
    effort, length limit, system prompt, history, the exact passages and the question); only
    complete answers (`end_turn`); kept an hour. A cached answer is checked against its sources
    again and costs nothing. JSON.
- **Decision (invalidation):** the documents' fingerprint is read from PostgreSQL with every
  search (`count(*)` and `max(updated_at)` of the scope's documents, one indexed query of about
  a millisecond). Every upload, processing step, new version or deletion changes it, so stale
  entries are never read again and expire on their own. No invalidation message can be lost,
  because there is none.
- **Decision (safety):** a cache never breaks a request: a Redis error is a miss, and Redis is
  left alone for 30 s after one (a breaker), so an outage adds no timeouts. Nothing read from
  Redis is executed (no pickles). Keys always carry the user, so results and answers are
  never shared between users. Evaluation runs and background jobs use no cache, so they
  measure the real work. `KNOWRIX_CACHE_BACKEND=memory|none` for tests and trials;
  `KNOWRIX_CACHE_ANSWERS_ENABLED=false` keeps every answer fresh.
- **Not cached, measured:** document metadata (`GET /documents` answers in 17–18 ms at the
  median, most of it HTTP and authentication; caching it would risk showing a stale status
  for a gain of a few milliseconds); the user lookup on every request (re-reading the role on
  every request is a security decision, TD-039).
- **Why:** a reranked search costs about half a second of CPU (EXP-L-1 baseline: 2.2 searches
  per second at most on this laptop), and every answer costs money; questions repeat (the same
  user, a refreshed page, a shared question). A cache hit costs a fingerprint query and a
  Redis round trip.
- **Alternatives:** invalidation by deleting keys on each change (an event can be lost, and
  every write path would have to know every key); versions per user kept in Redis (lost with
  Redis, or missed when a bump fails); caching in each process's memory only (not shared by
  several server processes; still available as `memory`); Anthropic prompt caching (the system
  prompt is under the minimum cacheable length, and the passages change with every question).

## TD-088: Rate limits per address for sign-in, per user for expensive work

- **Date:** 2026-12-22 (Phase 16)
- **Decision:** fixed windows counted in Redis (`INCR`, `EXPIRE`, shared by every server
  process), or in memory without Redis. Groups and defaults (`KNOWRIX_RATE_LIMITS`): `auth`
  10 per minute per client address (register, login, refresh: password guessing), `upload`
  30, `search` 120, `chat` 20 (answers cost money), `preview` 20 (CPU), `evaluation` 10 per
  minute per user. Over the limit: 429 `rate_limited` with `Retry-After`.
- **Decision (Redis down):** requests are let through and a warning logged; an outage of the
  counter must not take the API down. A breaker avoids a timeout on every request.
- **Why:** the master instruction asks for rate limits on sensitive endpoints; KI-015 (login
  guessing) and the cost of answers. Fixed windows are simple and cheap (one round trip); a
  burst of twice the limit across a window boundary is accepted.
- **Alternatives:** sliding windows or token buckets (smoother, more Redis work); a library
  such as slowapi (another dependency for about 100 lines); limits at a reverse proxy (Phase 20
  can add them; the application still knows users, the proxy only addresses).

## TD-089: OpenTelemetry for traces and metrics; Jaeger, Prometheus and Grafana locally

- **Date:** 2026-12-22 (Phase 17). Settles the pending "trace storage backend" decision: Jaeger.
- **Decision (traces):** the OpenTelemetry SDK with the FastAPI, SQLAlchemy and Celery
  instrumentations: one trace per request; database spans carry the SQL with placeholders,
  never values; hand-made spans for every pipeline step (`embeddings <model>`,
  `retrieval.dense`, `retrieval.sparse`, `retrieval.hybrid`, `retrieval.fusion`,
  `retrieval.rerank`, `answer.context`, `job.ingestion`, `job.embedding`, `job.evaluation`).
  The model call is a client span `chat <model>` with the GenAI semantic conventions
  (`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`,
  `gen_ai.request.max_tokens`, `gen_ai.response.model`, `gen_ai.response.finish_reasons`,
  `gen_ai.response.id`, `gen_ai.usage.*`), never prompt, passages or answer (opt-in in the
  conventions, not opted in). Celery carries the trace from the request that queues a job to
  the worker that runs it. Responses carry `X-Trace-ID`; log lines carry `trace_id` and
  `span_id`. Redis is not instrumented automatically (its spans would record cached document
  text); cache use is a metric. Exported over OTLP/HTTP to Jaeger, to the console, or nowhere
  (`KNOWRIX_TRACING_EXPORTER`, default `none`).
- **Decision (metrics):** OpenTelemetry metrics, with the stable HTTP conventions
  (`http.server.request.duration`), GenAI metrics (`gen_ai.client.operation.duration`,
  `gen_ai.client.token.usage`) and Nexora's own (`knowrix.step.duration`,
  `knowrix.llm.cost_usd`, `knowrix.answers`, `knowrix.cache.requests`,
  `knowrix.rate_limit.rejections`, `knowrix.jobs`, `knowrix.errors`, and gauges for dependency
  health, waiting jobs, dead letters, queue lengths and workers). Served at `GET /metrics`
  (Prometheus text, optional bearer token) and pushed over OTLP to Prometheus's receiver.
- **Decision (push, not scrape):** the API listens on 127.0.0.1 only, which a container cannot
  reach; the API and the worker push to the containers' published local ports instead.
- **Decision (stack):** a Compose profile `observability` (Jaeger 2.23, Prometheus 3.17 with 8
  alert rules, Grafana 13.4 with a provisioned 27-panel dashboard), all on 127.0.0.1, Grafana
  with a generated admin password and no anonymous access. Started only when wanted, so the
  laptop's memory is spared otherwise.
- **Health and error monitoring:** a health monitor in the API (every 30 s) turns the readiness
  checks, waiting jobs and dead letters into gauges; every error response is counted by code;
  alert rules cover a silent API or worker, a failing dependency, a server-error ratio above 5%,
  p95 above 5 s, dead letters, a queue backlog and spending above $5 an hour.
- **Why:** the master instruction names OpenTelemetry (with the GenAI conventions), Prometheus
  and Grafana. One API for traces and metrics keeps the application independent of the
  backends. Measured cost: about 2–7 ms per request for exporting, within noise for reranked
  search and answers (PERFORMANCE_REPORT).
- **Alternatives:** Grafana Tempo instead of Jaeger (traces inside Grafana, but one more
  configuration file and an object store for anything durable; Jaeger's own interface is enough
  locally, KI-079); prometheus_client metrics directly (no OTLP push, and a second
  instrumentation API next to the tracing one); scraping through `--host 0.0.0.0` (exposes the
  API on the network); logging prompts and answers in spans (privacy rules forbid it).

## TD-090: Timeouts everywhere, security headers, and audit tests generated from the routes

- **Date:** 2026-12-23 (Phase 18)
- **Decision (timeouts):** PostgreSQL connections time out after 5 s and statements after 60 s
  (`KNOWRIX_DATABASE_*_TIMEOUT_SECONDS`); every answer has an overall deadline of the SDK's
  timeouts and retries plus 5 s, and a streamed answer is cut off when the model's own time
  exceeds it (the client's reading speed does not count). Every outside dependency now has a
  bound: database, Redis (Phase 15 and 16 timeouts and breakers), the model.
- **Decision (headers):** every response carries `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy`,
  `Permissions-Policy` and, except on the interactive docs, `Content-Security-Policy:
  default-src 'none'; frame-ancestors 'none'`. 500 responses get them, and their request and
  trace IDs, in the error handler (Starlette sends them outside the middlewares). HSTS waits for
  HTTPS (Phase 20).
- **Decision (tests):** the audit tests take the routes from the app's OpenAPI schema, so every
  new endpoint is tested for missing and forged tokens, administrator access, other users'
  documents and malformed input without anyone remembering to add it.
- **Why:** the audit found an unreachable database blocking requests for about two minutes and
  no overall limit on waiting for the model (SECURITY_RELIABILITY_REPORT F1, F2).
- **Alternatives:** a timeout middleware for every request (would also cut off legitimate long
  uploads and streams); a security-header library (another dependency for a dozen lines); one
  test per endpoint written by hand (falls behind as endpoints are added).

## TD-091: GitHub Actions quality gates, a contract snapshot and an evaluation gate

- **Date:** 2026-12-23 (Phase 19)
- **Decision (CI):** `.github/workflows/ci.yml` on every push to `main`, every pull request and
  weekly: Ruff (style, bugs, security rules) and format; unit tests; integration tests against
  a `pgvector/pgvector:pg18` service in two parallel groups; combined coverage of at least 88%;
  `pip-audit` on every locked package. A throwaway token-signing secret is generated per job and
  masked; the service database password is a literal that exists only for one job. A missing
  database fails the run (`KNOWRIX_REQUIRE_DATABASE=1`) instead of skipping half the tests.
- **Decision (API contract):** the OpenAPI schema is committed (`tests/contract/openapi.json`);
  any change fails the unit tests until the snapshot is updated with it, and a breaking change
  (a removed path, method or field, or a field that became required) is named in the failure.
- **Decision (evaluation gate):** `.github/workflows/evaluation.yml` runs
  `experiments/evaluation_gate.py` when retrieval, generation, chunking, embeddings, ingestion,
  their settings, the datasets or the lock file change. It builds a temporary database, runs
  the app in process with the real models (stand-in answers), measures the golden dataset
  through the evaluation API (reranked and hybrid retrieval, answers) and compares every
  question with `evaluation/baselines/gate.json`. It fails when a key metric drops clearly
  (paired bootstrap, 95% interval below 0) and by at least 0.02. Checked: it passes against its
  own baseline and fails with reranking switched off (recall@3 −0.083).
- **Decision (merging):** pull requests, with the CI checks required before merging: branch
  protection on `main` (enabled 2026-12-23 with the user's approval) requires Lint and format,
  Unit tests, Integration tests (1) and (2), Coverage and Dependency audit, and since Frontend
  Phase 1 also Frontend and Production image and smoke test (approved 2026-12-23); it applies to
  administrators, forbids force pushes and deletion, and needs no approving review (one
  developer cannot approve their own pull request). The
  evaluation gate is not a required check: it runs only for some changes, and a required check
  that never starts would block every other pull request.
- **Why:** the master instruction asks for automated tests that must pass before merging, and
  evaluation regression tests when retrieval or generation changes.
- **Alternatives:** running the evaluation on every pull request (minutes and a model download
  for documentation changes); thresholds on means alone (noise on 70 questions would fail
  changes that do nothing, KI-070); a third-party coverage service (another account; the
  coverage report is in the job summary instead).

## TD-092: One production image, a hardened Compose stack, a least-privilege database role

- **Date:** 2026-12-23 (Phase 20)
- **Decision (image):** `backend/Dockerfile`, multi-stage: uv 0.13.5 installs exactly
  `uv.lock` (no development packages) on `python:3.12-slim-trixie`; the default embedding and
  reranking models are downloaded while building and every file is checked against a pinned
  SHA-256 (`app/prefetch.py --verify`); the runtime stage runs as user 10001, code owned by
  root, only `/data/uploads` writable; `HF_HUB_OFFLINE=1`. One image for `migrate`, `api`
  and `worker`, tagged per release.
- **Decision (stack):** `docker-compose.prod.yml`, project `knowrix-prod`, separate from the
  development stack. PostgreSQL and Redis on an internal network without internet and without
  published ports; the API published on `127.0.0.1:8080` for a TLS reverse proxy on the
  server; read-only filesystems, no capabilities, no privilege escalation, memory limits,
  rotated JSON logs; `migrate` must succeed before the API and worker start; each container
  receives only the settings it uses; monitoring as an optional profile.
- **Decision (settings):** with `KNOWRIX_ENVIRONMENT=production` the settings refuse to start
  with anything meant for development or tests (`production_problems`), listing every problem.
  Secrets are generated by `deploy/make_env.py` into an ignored `.env.production`, never printed.
- **Decision (database role):** the API and worker connect as `knowrix_app` (rows only:
  select, insert, update, delete, including tables later migrations add); `migrate` uses the
  owner and maintains the role (`app/db/app_role.py`).
- **Decision (client addresses):** the outside network has a fixed range and the API trusts
  `X-Forwarded-For` only from its gateway, where the reverse proxy connects from (F-20-1).
- **Decision (operations):** `deploy/backup.sh` (checked dump and uploads archive, optional
  retention) and `deploy/restore.sh`; rollback by image tag; migrations additive with tested
  downgrades; `deploy/smoke_test.py` after every deployment and in CI.
- **Also:** a 15-minute time limit per document job (KI-032); HSTS in production; database TLS
  settings; `commit` on `/health`.
- **Why:** the master instruction's Phase 20 list (production Docker configuration, Compose
  services, environment separation, secure configuration, migrations, health checks, logging,
  monitoring, backups, deployment documentation, rollback), and the items SECURITY.md deferred
  to Phase 20.
- **Alternatives:** Kubernetes (far more to run than one server needs); a platform service
  (a paid choice for the user, and the same image runs there); downloading models when a
  container starts (slower starts, a network dependency, nothing verified); separate images for
  API and worker (two builds that can drift); distroless or Alpine bases (no shell for the
  operator's backup and restore commands; musl wheels for ONNX Runtime are not published).

## TD-093: The frontend: Vite, React, TypeScript, Tailwind; cookie sessions; types from the contract

- **Date:** 2026-12-23 (Frontend Phase 1)
- **Decision (toolchain):** Vite 8 with React 19 and TypeScript 5.9 (`frontend/`), Tailwind CSS 4
  with the design tokens in `src/index.css`, React Router 8, TanStack Query 5 for server data
  (caching, polling a document's status), Vitest with Testing Library and jsdom, ESLint with
  typescript-eslint. Fonts (Atkinson Hyperlegible Next, Newsreader) installed from npm and
  served with the app.
- **Decision (sessions):** login with `"session": "cookie"` puts the refresh token in an
  `HttpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth` (`Secure` in production) and
  leaves it out of the response; `/auth/refresh` and `/auth/logout` read it when the body has no
  token. The access token lives in the app's memory only. The old JSON mode is unchanged for
  other clients (the API contract change is additive).
- **Decision (one origin):** the app calls `/api/v1` on its own address; Vite's proxy forwards
  it in development (the production proxy follows in F6), so no CORS and the strict cookie works.
- **Decision (types):** `src/api/schema.ts` is generated from the committed OpenAPI contract
  (`npm run api:types`); CI fails when it is out of date (`npm run api:check`).
- **Why:** the architecture named React, TypeScript and Tailwind (Phase 0); SECURITY.md planned
  the cookie "with the frontend"; generated types keep both halves of the API honest.
- **Alternatives:** oxlint (the template's linter: its native module is blocked by Smart App
  Control, KI-092); TypeScript 7 (the template's choice: openapi-typescript and typescript-eslint
  do not support it yet); Next.js (server rendering is not needed for a signed-in app, and the
  API is already a separate service); keeping tokens in `localStorage` (readable by any injected
  script); a CSS component library (the design system is small and specific).

## TD-094: The web app in production: nginx in front of the API, a strict content policy, browser tests

- **Date:** 2026-12-23 (Frontend Phase 6)
- **Decision (serving):** `frontend/Dockerfile` builds the app (Node 24) and serves it with
  `nginxinc/nginx-unprivileged` (user 101, read-only filesystem, no capabilities, 128 MB). The
  `web` service is the stack's only published port; nginx forwards `/api` to the API (resolved
  per request through Docker's DNS, streaming unbuffered, 26 MB uploads) and serves every other
  path as the app (`index.html` never cached, hashed assets cached for a year).
- **Decision (headers):** the app's pages carry `Content-Security-Policy: default-src 'self'`
  (no inline scripts or styles, no third-party anything, no framing), `X-Frame-Options: DENY`,
  `nosniff`, `no-referrer`, a restrictive `Permissions-Policy` and HSTS; the API keeps its own.
- **Decision (client addresses):** nginx takes the real client from `X-Forwarded-For` only from
  private networks (the server's proxy through Docker's gateway) and passes it on; the API trusts
  only nginx's fixed address. Access logs record paths without query strings, so searches and
  questions in addresses are never logged.
- **Decision (browser tests):** Playwright drives Chromium through the whole production stack
  (sign-up, upload, document, search, Ask, reload, sign-out), checks keyboard focus and headers,
  and runs axe (WCAG 2.1 A and AA) on eight pages: no serious or critical problem may remain.
  They run in the required "Production image and smoke test" CI job; locally in Microsoft's
  Playwright image sharing the web container's network (Smart App Control and browsers).
- **Also:** refreshing a session gets its own rate limit (`session`, 60 a minute per address)
  apart from logins (10): the app refreshes on every page load and in every tab.
- **Why:** the roadmap's F6 (the app in the production stack, a content policy, browser tests,
  an accessibility review).
- **Alternatives:** serving the app from the API (mixes concerns, and every app file would pass
  through Python); a separate domain for the app (CORS, and the session cookie could not be
  `SameSite=Strict`); Cypress (Playwright has an official image and runs headless Chromium in CI
  with one command).

## TD-095: Renamed Nexora; technical names keep "knowrix"

- **Date:** 2026-12-23
- **Decision:** The product is named **Nexora**: in the app, its page titles, the API title,
  the documentation, the alerts and the dashboards. The GitHub repository becomes
  `karthikeya0407/nexora` (GitHub redirects the old address). Technical names keep `knowrix`:
  settings (`KNOWRIX_…`), databases and roles (`knowrix`, `knowrix_app`), Docker images,
  containers and the Compose project, the session cookie (`knowrix_refresh`), the reranker's
  model folder, and the benchmark's datasets and experiment log.
- **Reason:** The owner's choice of name. Renaming what people see costs one change; renaming
  the technical names would also need every `.env` file and database converted and every
  signed-in user signed out, for no visible difference. The benchmark keeps its records as
  they were measured.
- **Alternatives:** renaming everything (above); keeping Knowrix.

## TD-096: A free demo on Hugging Face Spaces with Neon; invite-only sign-up

- **Date:** 2026-12-28
- **Decision:** The public demo runs on Hugging Face Spaces (free CPU: 2 cores, 16 GB) as one
  container (nginx, the API, the Celery worker and a private Redis), with the database on
  Neon's free PostgreSQL. Sign-up there needs an invite code (`KNOWRIX_REGISTRATION_INVITE_CODE`,
  checked before anything else, in constant time); answers are capped at $0.25 per account per
  day.
- **Reason:** the owner wanted it live for free. Hugging Face's free hardware is the only free
  option found with enough memory for the local models, and needs no card; Redis can be local
  because job state lives in PostgreSQL (TD-086). The Claude credits are the owner's, so
  strangers must not be able to spend them.
- **Alternatives:** Oracle Cloud's free server (the stack unchanged, never sleeps, but sign-up
  needs a card the owner's bank may refuse); Render or Koyeb free tiers (512 MB, too small);
  open sign-up with only a daily cap (many accounts could still spend the credits).

## TD-097: The free public address is a Cloudflare quick tunnel from the owner's PC

- **Date:** 2026-12-28
- **Decision:** The production stack on the owner's PC is reached from the internet through a
  Cloudflare quick tunnel (`cloudflared` in the Compose profile `tunnel`, sharing the web
  container's network). Sign-up is invite-only and answers are capped at $0.25 per account per
  day; nginx trusts the tunnel's X-Forwarded-For so rate limits count real visitors.
- **Reason:** Hugging Face began requiring a paid plan for Docker Spaces (TD-096 still works
  there on PRO), Vercel's serverless functions cannot run the worker or the local models, and
  Oracle's free server needs a card the owner's bank may refuse. A quick tunnel is free, needs
  no account, and serves the stack already tested on this PC.
- **Alternatives:** Hugging Face PRO; Oracle Cloud Always Free; a named Cloudflare tunnel with a
  domain for a fixed address.

## TD-098: Knowrix again

- **Date:** 2026-12-28
- **Decision:** The product is named **Knowrix** again (reverses TD-095): the app, the API title,
  the documentation, alerts, dashboards, the showcase site and the screenshots. The GitHub
  repository is renamed back to `karthikeya0407/knowrix`; GitHub redirects `…/nexora`, and the
  showcase site moves back to `karthikeya0407.github.io/knowrix`. Technical names were never
  renamed, so nothing else changes. The local folder keeps its name.
- **Reason:** the owner's choice.

## TD-099: A fixed address on Vercel in front of the tunnel

- **Date:** 2026-12-28
- **Decision:** The built web app is published on Vercel's free plan (static files and
  `vercel.json`, by `deploy/vercel/deploy.py`) at https://knowrix-woad.vercel.app, with `/api`
  rewritten to the Cloudflare tunnel of TD-097 and nginx's security headers repeated. The
  owner republishes after a tunnel restart; visitors' address never changes.
- **Reason:** the owner wanted a readable, fixed address without buying a domain. Vercel's
  functions cannot run the worker or the local models (250 MB limit, short runs), but its
  rewrites can front the server on the PC; checked end to end through it: invite-only
  sign-up, the session cookie on the vercel.app origin, uploads, and streamed answers.
- **Alternatives:** a domain with a named Cloudflare tunnel (fixed and cleaner, but paid);
  keeping only the random tunnel address.

## Pending decisions

| Topic | Decide in (backend phase) |
|---|---|
| CPU vs GPU for reranking | 11 |
| Sparse retrieval implementation (PostgreSQL FTS vs true BM25) | 9 |
| LLM provider and model | 12 |
| Hosting provider | 20 |

Decided: repository visibility is **public** (Phase 0); async SQLAlchemy with psycopg 3
(TD-025) and UUID v7 primary keys (TD-027) (Phase 2); token storage and revocation (TD-036)
and the password-hashing library (TD-034) (Phase 3); file storage for uploads (TD-042)
(Phase 4); parsing libraries (TD-049) and in-server background processing until Phase 15
(TD-055) (Phase 5); chunking strategies and defaults (TD-061, TD-066), token counting (TD-063) and
semantic chunking against an embedder interface (TD-065) (Phase 6); embedding runtime, CPU
(TD-070), vector storage and indexes (TD-071) and the default embedding model (TD-072)
(Phase 7); the evaluation framework, Ragas's definitions without the library (TD-085)
(Phase 14); background jobs in Celery workers with Redis (TD-086) (Phase 15); caching
(TD-087) and rate limits (TD-088) (Phase 16); OpenTelemetry with Jaeger, Prometheus and
Grafana (TD-089) (Phase 17).
