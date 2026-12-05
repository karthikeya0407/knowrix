# Backend Architecture

_Version 1.0, end of Backend Phase 1 (2026-12-05). The system-wide target design is in
[ARCHITECTURE.md](ARCHITECTURE.md); this document describes the backend as built._

## Layers

Code depends only on layers below it. API routes contain no business logic, and only
repositories talk to the database.

```
  HTTP request
      │
┌─────▼──────────────────────────────────────────────────────────────┐
│ Middleware      RequestContextMiddleware → CORSMiddleware          │  app/core/middleware.py
├────────────────────────────────────────────────────────────────────┤
│ API             routers + endpoints, request/response schemas      │  app/api/v1/, app/schemas/
├────────────────────────────────────────────────────────────────────┤
│ Services        business logic                    (from Phase 3)   │  app/services/
├────────────────────────────────────────────────────────────────────┤
│ Repositories    database queries                  (from Phase 2)   │  app/repositories/
├────────────────────────────────────────────────────────────────────┤
│ Database        connection, sessions, models      (interface now)  │  app/db/
└────────────────────────────────────────────────────────────────────┘
  Cross-cutting: app/core/ (config, logging, errors, middleware)
```

## Folder structure (as built)

```
backend/
├── app/
│   ├── main.py                     # create_app() factory, lifespan, CORS, router mounting
│   ├── core/
│   │   ├── config.py               # Settings (Pydantic Settings, KNOWRIX_ prefix)
│   │   ├── logging_config.py       # JSON / console logging, request_id context variable
│   │   ├── exceptions.py           # AppError hierarchy + exception handlers
│   │   └── middleware.py           # request ID + access log (plain ASGI)
│   ├── api/
│   │   └── v1/
│   │       ├── router.py           # combines every v1 endpoint group
│   │       └── endpoints/
│   │           └── health.py       # /health, /health/ready
│   ├── schemas/
│   │   └── health.py               # HealthResponse, CheckResult, ReadinessResponse
│   └── db/
│       └── interface.py            # Database Protocol + attach_database()
├── tests/
│   ├── conftest.py                 # settings, app, client fixtures
│   ├── test_health.py              # 6 tests
│   └── test_errors.py              # 9 tests
├── .env.example                    # documented configuration template (committed)
├── .env                            # local configuration (ignored by Git)
├── .python-version                 # 3.12
├── pyproject.toml                  # dependencies, pytest and Ruff settings
└── uv.lock                         # exact dependency versions
```

Planned additions follow the modules in the master instruction: `services/`, `repositories/`,
`models/` (Phase 2), `auth/` (3), `ingestion/` (5), `chunking/` (6), `embeddings/` (7),
`retrieval/` (8–11), `generation/` (12–13), `evaluation/` (14), `workers/` (15).

## Request lifecycle

1. **Uvicorn** receives the HTTP request and calls the ASGI app.
2. **RequestContextMiddleware** picks a request ID (a safe incoming `X-Request-ID`, or a new
   UUID4 hex), stores it in the `request_id_var` context variable and starts a timer.
3. **CORSMiddleware** answers browser preflight requests and adds CORS headers for allowed
   origins.
4. **FastAPI** matches the route under `/api/v1`, validates input, injects dependencies
   (`Depends(get_settings)`) and calls the endpoint.
5. The endpoint returns a **Pydantic schema**, which FastAPI serializes to JSON.
6. On an error, an **exception handler** builds the standard error body (see
   [API_DOCUMENTATION.md](API_DOCUMENTATION.md#error-format)).
7. The middleware adds the `X-Request-ID` response header and writes one access-log line.

Every log line written during the request carries the same `request_id`, because
`RequestIdFilter` reads it from the context variable.

## Application lifecycle

- **`create_app(settings)`:** configures logging, builds the FastAPI app, stores settings on
  `app.state.settings`, creates an empty `app.state.readiness_checks`, adds middleware,
  registers exception handlers and mounts the v1 router.
- **`lifespan` startup:** logs "Starting Knowrix" with version and environment. Database and
  Redis connections will open here from Phase 2.
- **`lifespan` shutdown:** closes the attached database (if any) and logs "Shutting down".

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
to 2 seconds (`asyncio.wait_for`). Phase 2 registers the database with
`attach_database(app, database)`; later phases add Redis and the workers the same way.

## Design principles applied in Phase 1

- **Fail fast:** invalid configuration stops startup with a clear validation error.
- **Testability:** the factory, dependency overrides and the Database Protocol let tests run
  with no server, no `.env` and no real database.
- **Safe by default:** generic error messages, no echoed input, docs off in production,
  restricted CORS (see [SECURITY.md](SECURITY.md)).
