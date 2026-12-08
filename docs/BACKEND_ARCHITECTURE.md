# Backend Architecture

_Version 5.0, end of Backend Phase 5 (2026-12-08). The system-wide target design is in
[ARCHITECTURE.md](ARCHITECTURE.md); this document describes the backend as built._

## Layers

Code depends only on layers below it. API routes contain no business logic, and only
repositories talk to the database.

```
  HTTP request
      │
┌─────▼──────────────────────────────────────────────────────────────┐
│ Middleware      RequestContext → CORS → BodySizeLimit              │  app/core/middleware.py
├────────────────────────────────────────────────────────────────────┤
│ API             routers + endpoints, schemas, guards               │  app/api/, app/schemas/
├────────────────────────────────────────────────────────────────────┤
│ Services        business logic; commit units of work               │  app/services/
│                 (+ IngestionRunner, run after the response)        │
├────────────────────────────────────────────────────────────────────┤
│ Repositories    database queries; flush, never commit              │  app/repositories/
├────────────────────────────────────────────────────────────────────┤
│ Database        engine + pool, session per request, models         │  app/db/, app/models/
└────────────────────────────────────────────────────────────────────┘
        │
  PostgreSQL 18 + pgvector (Docker), schema managed by Alembic         backend/alembic/
  Uploaded files: FileStorage → local upload folder                    app/core/storage.py
  Text extraction: parsers and cleaning, no database access            app/ingestion/
  Cross-cutting: app/core/ (config, logging, errors, middleware, file checks, storage)
```

## Folder structure (as built)

```
backend/
├── app/
│   ├── main.py                     # create_app() factory, lifespan, middleware, storage, routers
│   ├── core/
│   │   ├── config.py               # Settings (Pydantic Settings, KNOWRIX_ prefix)
│   │   ├── logging_config.py       # JSON / console logging, request_id context variable
│   │   ├── exceptions.py           # AppError hierarchy (+ response headers) + exception handlers
│   │   ├── middleware.py           # request ID + access log; request size limit (plain ASGI)
│   │   ├── security.py             # Argon2id passwords, JWT access tokens, refresh-token hashes
│   │   ├── files.py                # upload checks: clean name, type by content, size, SHA-256
│   │   └── storage.py              # FileStorage Protocol (save, load, delete), LocalFileStorage
│   ├── api/
│   │   ├── dependencies.py         # SettingsDep (app's settings), CurrentUser, require_role(...)
│   │   └── v1/
│   │       ├── router.py           # combines every v1 endpoint group
│   │       └── endpoints/
│   │           ├── health.py       # /health, /health/ready
│   │           ├── auth.py         # /auth/register, /login, /refresh, /logout, /me
│   │           └── documents.py    # /documents: upload, versions, list, get, status, process, content, delete
│   ├── schemas/
│   │   ├── health.py               # HealthResponse, CheckResult, ReadinessResponse
│   │   ├── auth.py                 # Register/Login/Refresh requests, TokenResponse, UserResponse
│   │   └── documents.py            # Document(Detail|List|Status|Content|Block)Response, DocumentVersionResponse
│   ├── services/
│   │   ├── auth.py                 # AuthService: register, login, refresh, logout
│   │   ├── documents.py            # DocumentService: upload, add_version, get, status, process_again, get_content, list, delete
│   │   └── ingestion.py            # IngestionRunner (one background run), recover_interrupted_jobs
│   ├── db/
│   │   ├── interface.py            # Database Protocol (ping, close, session_factory) + attach_database()
│   │   ├── postgres.py             # PostgresDatabase: async engine, pool, session factory
│   │   └── session.py              # get_session / SessionDep: one session per request
│   ├── models/                     # 15 tables (see DATABASE_SCHEMA.md)
│   │   ├── base.py                 # Base, naming convention, ID and timestamp mixins, enum_type()
│   │   ├── users.py                # Role, User
│   │   ├── documents.py            # Document, DocumentVersion, ProcessingJob, DocumentBlock, Chunk, Embedding
│   │   ├── chat.py                 # Conversation, Message, Citation
│   │   ├── evaluation.py           # EvaluationDataset, EvaluationRun
│   │   ├── audit.py                # AuditEvent
│   │   ├── tokens.py               # RefreshToken
│   │   └── __init__.py             # imports every model so Base.metadata knows all tables
│   └── repositories/
│       ├── base.py                 # Repository[Model]: get, add, delete, flush; IntegrityError → 409
│       ├── users.py                # RoleRepository, UserRepository (get_by_email, get_with_role)
│       ├── tokens.py               # RefreshTokenRepository (locked lookup, revoke a family)
│       ├── audit.py                # AuditEventRepository.record (with target type and ID)
│       └── documents.py            # Document (owner-limited), DocumentVersion, DocumentBlock, ProcessingJob repositories
│   └── ingestion/                  # no database, no web framework: bytes in, blocks out
│       ├── results.py              # Block, ParsedDocument, IngestionError and its subclasses
│       ├── cleaning.py             # normalize_text, unwrap_lines, page numbers, repeated lines
│       ├── pdf.py                  # pdfplumber: lines, headings, tables, headers/footers removed
│       ├── word.py                 # python-docx, after the ZIP size check
│       ├── webpage.py              # Beautiful Soup (html.parser): visible text only
│       ├── plain_text.py           # TXT and Markdown
│       └── pipeline.py             # extract_document: pick the parser, positions, text hash, metadata
├── alembic/
│   ├── env.py                      # URL from Settings, Base.metadata, selector loop on Windows
│   ├── script.py.mako              # template for new migrations
│   └── versions/                   # 5d4173b6cd21 (initial schema), 839f67df9b62 (refresh tokens, roles),
│                                   # 5ae1e4bc35c6 (document blocks)
├── alembic.ini                     # Alembic settings (no database URL), Ruff post-write hooks
├── tests/
│   ├── conftest.py                 # settings, database (fake), app, client fixtures
│   ├── fakes.py                    # FakeDatabase
│   ├── pdf_factory.py              # builds small real PDFs in memory for tests
│   ├── test_health.py              # 7 tests
│   ├── test_errors.py              # 9 tests
│   ├── test_database_errors.py     # 2 tests
│   ├── test_security.py            # 12 tests
│   ├── test_files.py               # 23 tests
│   ├── test_storage.py             # 6 tests
│   ├── test_cleaning.py            # 19 tests
│   ├── test_parsers.py             # 29 tests
│   └── integration/                # need PostgreSQL; use the knowrix_test database
│       ├── conftest.py             # migrated_database, session, anyio_backend fixtures
│       ├── test_database.py        # 9 tests
│       ├── test_auth.py            # 15 tests
│       ├── test_documents.py       # 17 tests
│       └── test_ingestion.py       # 18 tests
├── .env.example                    # documented configuration template (committed)
├── .env                            # local configuration (ignored by Git)
├── uploads/                        # uploaded files, created on the first upload (ignored by Git)
├── .python-version                 # 3.12
├── pyproject.toml                  # dependencies, pytest and Ruff settings
└── uv.lock                         # exact dependency versions

Repository root: docker-compose.yml (PostgreSQL), .env.example (its settings), .env (ignored)
```

Planned additions follow the modules in the master instruction: `chunking/` (6), `embeddings/` (7), `retrieval/` (8–11), `generation/`
(12–13), `evaluation/` (14), `workers/` (15).

## Request lifecycle

1. **Uvicorn** receives the HTTP request and calls the ASGI app.
2. **RequestContextMiddleware** picks a request ID (a safe incoming `X-Request-ID`, or a new
   UUID4 hex), stores it in the `request_id_var` context variable and starts a timer.
3. **CORSMiddleware** answers browser preflight requests and adds CORS headers for allowed
   origins.
4. **BodySizeLimitMiddleware** refuses a body over `KNOWRIX_MAX_UPLOAD_BYTES` + 64 KiB with
   413, from `Content-Length` or while the bytes arrive (TD-044).
5. **FastAPI** matches the route under `/api/v1`, validates input, injects dependencies
   (`SettingsDep`, `SessionDep`, `CurrentUser`, `StorageDep`) and calls the endpoint.
6. The endpoint returns a **Pydantic schema**, which FastAPI serializes to JSON.
7. On an error, an **exception handler** builds the standard error body (see
   [API_DOCUMENTATION.md](API_DOCUMENTATION.md#error-format)).
8. The middleware adds the `X-Request-ID` response header and writes one access-log line.

Every log line written during the request carries the same `request_id`, because
`RequestIdFilter` reads it from the context variable.

## Application lifecycle

- **`create_app(settings, database=None, storage=None)`:** configures logging, builds the
  FastAPI app, stores settings on `app.state.settings` (read by `SettingsDep`, TD-048), creates
  `app.state.readiness_checks`, attaches the database (`PostgresDatabase` unless a test passes
  a fake) and the file storage (`LocalFileStorage(settings.upload_dir)` unless a test passes
  its own), adds middleware, registers exception handlers and mounts the v1 router.
- **Connections are lazy:** creating the engine does not connect. The first query opens a
  pooled connection, so the app starts even while the database is down (readiness then
  reports 503 until it is back).
- **`lifespan` startup:** logs "Starting Knowrix" with version and environment, then marks
  ingestion jobs interrupted by the last stop as failed (at most 10 s; skipped for a fake
  database; a database error only logs a warning, TD-056).
- **`lifespan` shutdown:** closes the database's connection pool and logs "Shutting down".

## Database access

1. An endpoint asks for `session: SessionDep`.
2. `get_session` opens an `AsyncSession` from `app.state.database.session_factory`.
3. A service (or, for simple reads, the endpoint) uses repositories, which run queries and
   `flush`, so database rules are checked immediately.
4. The caller runs `await session.commit()` when the unit of work is complete.
5. If anything raises before that, `get_session` rolls back; the session is always closed.

| Failure | Becomes |
|---|---|
| Unique / foreign-key / restrict / check violation (`IntegrityError`) | 409 `conflict` |
| Connection refused or lost, pool exhausted | 503 `service_unavailable` |

On Windows the server needs the selector event loop for async psycopg: run with `--reload`, or
add `--loop asyncio:SelectorEventLoop` (TD-029, KNOWN_ISSUES KI-011).

## Authentication and authorization (Phase 3)

```
POST /auth/login ─► endpoint ─► AuthService.login ─► UserRepository / RefreshTokenRepository /
                                     │                AuditEventRepository ─► commit
                                     └─► security.py (verify Argon2id hash, sign JWT, new refresh token)

GET /auth/me ─► get_current_user (Depends):
                  Authorization: Bearer <jwt> ─► decode_access_token (signature, exp, type)
                  ─► UserRepository.get_with_role ─► active? ─► endpoint receives the User
```

| Piece | Role |
|---|---|
| `app/core/security.py` | The only code that knows how passwords are hashed and tokens are made and checked |
| `AuthService` | Registration, login, refresh (rotation, reuse detection), logout; writes audit events; commits |
| `get_current_user` / `CurrentUser` | Turns the bearer token into a `User`, re-read from the database on every request |
| `require_role(*names)` | Dependency factory: 403 unless the user's role is listed |
| `AuthenticationError` | 401 with `WWW-Authenticate: Bearer`; `AppError.headers` lets any error add headers |

Protect a future endpoint with `user: CurrentUser` (login required) or
`Depends(require_role("administrator"))` (role required). Decisions: TECHNICAL_DECISIONS
TD-034 to TD-040.

## Document management (Phase 4)

```
POST /documents/upload ─► BodySizeLimitMiddleware ─► endpoint (CurrentUser, UploadFile)
   ─► DocumentService.upload
        ├─► check_file in a worker thread: clean name, type by extension + content, size, SHA-256
        ├─► DocumentRepository.add ─► FileStorage.save("<document id>/<random id>.<ext>")
        └─► DocumentVersionRepository.add + AuditEventRepository.record ─► commit
            (on any failure after the save: the saved file is deleted again)

DELETE /documents/{id} ─► DocumentService.delete
   ─► get_visible(for_update) ─► delete rows + audit ─► commit ─► FileStorage.delete each file
```

| Piece | Role |
|---|---|
| `app/core/files.py` | The only code that decides whether an upload is acceptable (TD-043) |
| `app/core/storage.py` | The only code that reads or writes the upload folder; `FileStorage` lets a cloud store replace it (TD-042) |
| `DocumentService` | Ownership filter (`None` for administrators, TD-045), versions (TD-046), commit order (TD-047), audit events |
| `DocumentRepository` | Every query takes `owner_id`; `get_visible` can lock the row and load versions |
| `BodySizeLimitMiddleware` | Stops oversized requests before they are read (TD-044) |

Uploaded file contents are never logged or written to the audit log.

## Document ingestion (Phase 5)

```
POST /documents/upload (or /versions, or /process)
   ─► DocumentService: version + processing_jobs row (queued) + audit ─► commit
   ─► 201 / 202 sent to the client
   ─► BackgroundTasks: IngestionRunner.run(job_id)            (own database sessions)
        1. _start:   lock document, then job ─► job running, document processing ─► commit
        2. _extract: FileStorage.load ─► extract_document in a worker thread
                       ├─► parser by content type: pdf / word / webpage / plain_text
                       ├─► normalize_text on every piece of text
                       └─► blocks + positions + text hash + metadata (or an IngestionError)
        3. _finish:  lock document, then job ─► replace blocks, metadata, duplicate check
                     ─► job succeeded / failed, document ready / failed (newest version only)
                     ─► audit event ─► commit

Startup (lifespan): recover_interrupted_jobs ─► queued / running jobs marked failed
```

| Piece | Role |
|---|---|
| `app/ingestion/` | Pure parsing: bytes and a content type in, blocks out. No database, no FastAPI, so it can move to a Celery worker unchanged (Phase 15) |
| `extract_document` | Picks the parser, drops empty blocks, decides `needs_ocr` vs `no_text`, computes positions, the text hash and the shared metadata (TD-050, TD-054) |
| `IngestionRunner` | One job's life: start, extract, finish; never raises; logs only error types (TD-055, TD-057) |
| `recover_interrupted_jobs` | Marks jobs stopped by a restart as failed at startup (TD-056) |
| `DocumentService.process_again`, `get_content` | Re-queue a version (409 while it is being processed); read blocks of a `ready` document (TD-059) |

Locks are always taken document first, then job, in both the runner and the service, so they
cannot deadlock. Only the newest version changes the document's status.

## Configuration

`Settings` in `app/core/config.py` reads, in priority order: values passed in code (tests),
environment variables, `.env`, then defaults. Invalid values stop the app at startup.

| Variable | Default | Values |
|---|---|---|
| `KNOWRIX_ENVIRONMENT` | `development` | `development`, `test`, `production` |
| `KNOWRIX_DEBUG` | `false` | bool (currently unused, KI-009) |
| `KNOWRIX_LOG_LEVEL` | `INFO` | `DEBUG` … `CRITICAL` |
| `KNOWRIX_LOG_FORMAT` | `json` | `json`, `console` |
| `KNOWRIX_CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list of origins |
| `KNOWRIX_API_V1_PREFIX` | `/api/v1` | string |
| `KNOWRIX_DATABASE_HOST` | `127.0.0.1` | string |
| `KNOWRIX_DATABASE_PORT` | `5432` | 1–65535 |
| `KNOWRIX_DATABASE_NAME` | `knowrix` | string |
| `KNOWRIX_DATABASE_USER` | `knowrix` | string |
| `KNOWRIX_DATABASE_PASSWORD` | empty | secret; must match `POSTGRES_PASSWORD` in the root `.env` |
| `KNOWRIX_DATABASE_POOL_SIZE` | `5` | ≥ 1 |
| `KNOWRIX_DATABASE_MAX_OVERFLOW` | `10` | ≥ 0 |
| `KNOWRIX_DATABASE_POOL_TIMEOUT` | `30.0` | seconds, > 0 |
| `KNOWRIX_DATABASE_ECHO` | `false` | log every SQL statement (values stay hidden) |
| `KNOWRIX_JWT_SECRET_KEY` | empty | secret, at least 32 characters; the app refuses to start without it |
| `KNOWRIX_JWT_ALGORITHM` | `HS256` | only `HS256` |
| `KNOWRIX_ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | 1–60 |
| `KNOWRIX_REFRESH_TOKEN_EXPIRE_DAYS` | `7` | 1–30 |
| `KNOWRIX_UPLOAD_DIR` | `uploads` | folder for uploaded files; relative paths are inside `backend/` |
| `KNOWRIX_MAX_UPLOAD_BYTES` | `26214400` (25 MB) | 1 byte – 1 GiB |
| `KNOWRIX_INGESTION_MAX_PAGES` | `2000` | 1 – 100,000; PDFs with more pages are refused when their text is read |

`get_settings()` is cached (`lru_cache`), so `.env` is read once per process.

## Logging

| Format | Use | Example |
|---|---|---|
| `console` | Local development | `2026-12-02 14:24:28,729 INFO [-] knowrix: Starting Knowrix` |
| `json` | Production; one JSON object per line | `{"timestamp": "...", "level": "INFO", "logger": "knowrix.access", "message": "GET /api/v1/health 200", "request_id": "...", "status_code": 200, "duration_ms": 0.3}` |

- Uvicorn's server logs go through the same handler. Uvicorn's own access log is disabled
  because `knowrix.access` replaces it.
- Fields passed with `extra=` become JSON fields.

## Readiness checks

A readiness check is an async function that raises if its dependency is unavailable. The
readiness endpoint runs all registered checks concurrently (`asyncio.gather`), each limited
to 2 seconds (`asyncio.wait_for`). `attach_database(app, database)` registers the database's
`ping()` (`SELECT 1`); later phases add Redis and the workers the same way.

## Design principles applied in Phases 1 to 5

- **Fail fast:** invalid configuration, or a missing JWT secret, stops startup with a clear
  error.
- **Thin endpoints:** endpoints call one service method; services hold the rules and commit.
- **Testability:** the factory, dependency overrides and the Database Protocol let tests run
  with no server, no `.env` and no real database.
- **Safe by default:** generic error messages, no echoed input, docs off in production,
  restricted CORS (see [SECURITY.md](SECURITY.md)).
- **The database enforces the rules:** uniqueness, lowercase emails, valid statuses, vector
  sizes and delete behaviour are constraints, so they hold even for code that has bugs.
- **Explicit over implicit:** no lazy loading, no auto-commit; every schema change is a
  reviewed migration.
- **Never trust the client:** file types are proven by content, file names never reach the
  disk, and another user's document looks the same as one that does not exist.
- **Treat file contents as hostile:** every parser failure becomes a fixed, safe message;
  size, page and decompression limits are checked before the expensive work; slow work runs
  after the response, off the event loop.
- **Keep the core independent:** the ingestion package knows nothing about HTTP or the
  database, so the same code can run in a background worker later.
