# Testing Report

_Updated at the end of every backend phase._

## How to run

From `C:\dev\knowrix\backend`:

```powershell
uv run python -m pytest -v
uv run ruff check .
uv run ruff format --check .
```

`python -m pytest` is required on this machine because `pytest.exe` is blocked by Smart App
Control (KNOWN_ISSUES KI-005).

The 8 integration tests need PostgreSQL from `docker-compose.yml` (start Docker Desktop, then
`docker compose up -d` in `C:\dev\knowrix`). Without it they are **skipped**, not failed.
Run only the fast tests with `uv run python -m pytest -m "not integration"`.

## Configuration (`pyproject.toml`)

| Setting | Effect |
|---|---|
| `testpaths = ["tests"]` | Only `backend/tests` is searched |
| `pythonpath = ["."]` | Tests import `app` directly |
| `addopts = "-ra --strict-markers"` | Summary of non-passing tests; unknown markers are errors |
| `filterwarnings = ["error"]` | Any warning, including deprecations, fails the run |
| `markers = ["integration: ..."]` | Label for tests that need the real database (Phase 2) |

## Test design

- **Fixtures** (`tests/conftest.py`): `settings` (fixed test values, `.env` ignored),
  `app` (fresh app per test, `get_settings` overridden), `client` (`TestClient` that also runs
  startup and shutdown).
- **No external services:** a `FakeDatabase` implements the `Database` Protocol, with options to
  fail or hang.
- **Test-only routes** trigger each error type on purpose (`/test/crash`, `/test/not-found`,
  `/test/items`); they exist only inside the test app.

## Backend Phase 1 results

Run on 2026-12-05: Windows 11, Python 3.12.10, pytest 9.2.0.

**15 passed, 0 failed, 0 skipped, 0 warnings in 0.32 s.**

| File | Test | Checks | Result |
|---|---|---|---|
| test_health.py | `test_liveness_returns_service_details` | 200 with service, version, environment from test settings | ✅ |
| test_health.py | `test_readiness_is_ready_when_no_checks_are_registered` | 200 `ready`, empty checks | ✅ |
| test_health.py | `test_readiness_is_ready_when_database_is_reachable` | 200, `database: ok` | ✅ |
| test_health.py | `test_readiness_returns_503_when_database_is_down` | 503, error type only, internal host not leaked | ✅ |
| test_health.py | `test_readiness_times_out_a_hanging_check` | 503 `TimeoutError` (timeout shortened to 0.05 s) | ✅ |
| test_health.py | `test_database_is_closed_on_shutdown` | `close()` called after shutdown, not before | ✅ |
| test_errors.py | `test_unknown_url_returns_404_in_standard_format` | 404 `not_found`, standard error shape | ✅ |
| test_errors.py | `test_wrong_method_returns_405` | 405 `method_not_allowed` | ✅ |
| test_errors.py | `test_app_error_uses_its_own_status_and_message` | `NotFoundError` → 404 with its message | ✅ |
| test_errors.py | `test_invalid_input_returns_422_without_echoing_the_input` | 422, location given, input not echoed | ✅ |
| test_errors.py | `test_unexpected_crash_returns_generic_500` | 500 generic message, no internals, no traceback | ✅ |
| test_errors.py | `test_every_response_gets_a_request_id` | 32-character generated ID in header | ✅ |
| test_errors.py | `test_safe_incoming_request_id_is_reused` | `abc-123` is kept | ✅ |
| test_errors.py | `test_unsafe_incoming_request_id_is_replaced` | 200-character ID is replaced | ✅ |
| test_errors.py | `test_error_body_and_header_share_the_same_request_id` | Body and header IDs match | ✅ |

**Static checks:** `ruff check .`: all checks passed (rules E, F, W, I, B, UP, S, ASYNC).
`ruff format --check .`: all files formatted.

## Manual verification (Backend Phase 1)

| Check | Result |
|---|---|
| `uv run python -m uvicorn app.main:app --reload` starts; startup log shows "Starting Knowrix" | ✅ 2026-12-02 |
| Live server: `/health` 200, `/health/ready` 200, unknown URL 404 in standard format with `X-Request-ID` | ✅ 2026-12-02 |
| `/docs` opened in the browser; `GET /api/v1/health` executed from Swagger UI | ✅ 2026-12-02 |
| Ctrl+C shutdown runs the lifespan shutdown | ✅ 2026-12-02 |
| Production settings: `/docs` and OpenAPI schema return 404 | ✅ 2026-12-05 |
| CORS: allowed origin gets `access-control-allow-origin`; unlisted origin is refused | ✅ 2026-12-05 |

## Backend Phase 2 results

Windows 11, Python 3.12.10, pytest 9.2.0, anyio 4.16.0, PostgreSQL 18.7 + pgvector 0.8.7 in
Docker.

| Run | Result |
|---|---|
| 2026-12-06, user's run after Step 12 | **26 passed** in 2.39 s |
| 2026-12-07, first run of the day | **Error:** psycopg could not load; Smart App Control blocked its bundled `libcrypto` DLL once (KNOWN_ISSUES KI-013) |
| 2026-12-07, immediately again | **26 passed, 0 failed, 0 skipped, 0 warnings** in 2.16 s |
| 2026-12-07, fast tests only (`-m "not integration"`) | 18 passed, 8 deselected in 0.67 s |

### Test design added in Phase 2

- **`tests/integration/conftest.py`:** `migrated_database` (once per run: drop and recreate
  `knowrix_test`, apply the Alembic migrations, drop it at the end; skip if PostgreSQL is
  unreachable), `session` (an `AsyncSession` inside a transaction that is rolled back after each
  test), `anyio_backend` (asyncio with the selector event loop, TD-029).
- **Async tests** use the `anyio` pytest plugin (`@pytest.mark.anyio`); no new dependency.
- `FakeDatabase` gained `session_factory = None` to match the extended `Database` Protocol.
- One Phase 1 health test was added in Phase 2: `test_app_uses_postgres_by_default`.

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| integration/test_database.py | `test_migrations_match_the_models` | `alembic check` finds no difference between models and migrated database | ✅ |
| integration/test_database.py | `test_user_is_saved_with_database_defaults` | UUID version 7; `is_active` true and `created_at` set by the database | ✅ |
| integration/test_database.py | `test_user_lookup_by_email_ignores_case` | `ADA@Example.com` finds `ada@example.com` | ✅ |
| integration/test_database.py | `test_duplicate_email_raises_conflict` | Unique violation → `ConflictError` "already exists" | ✅ |
| integration/test_database.py | `test_uppercase_email_is_rejected_by_the_database` | `CHECK` violation → `ConflictError` | ✅ |
| integration/test_database.py | `test_role_in_use_cannot_be_deleted` | `RESTRICT` → `ConflictError` "still in use" | ✅ |
| integration/test_database.py | `test_deleting_a_user_deletes_their_documents` | `CASCADE` removes the user's documents | ✅ |
| integration/test_database.py | `test_failed_request_rolls_back_its_changes` | Request failing after an insert leaves 0 rows; a committing request leaves 1 | ✅ |
| test_database_errors.py | `test_lost_database_connection_returns_503` | `OperationalError` → 503 `service_unavailable`; internal address not leaked | ✅ |
| test_database_errors.py | `test_full_connection_pool_returns_503` | Pool `TimeoutError` → 503; pool details not leaked | ✅ |
| test_health.py | `test_app_uses_postgres_by_default` | `create_app()` attaches `PostgresDatabase` | ✅ |

The 15 Phase 1 tests still pass.

**Static checks:** `ruff check .`: all checks passed. `ruff format --check .`: 37 files formatted.

### Manual verification (Backend Phase 2)

| Check | Result |
|---|---|
| `docker compose up -d`; container `healthy`; `127.0.0.1:5432` only | ✅ 2026-12-05 |
| App logs in with the user's own password (checked by length and success, never printed) | ✅ 2026-12-05 |
| Live server: `/health/ready` 200 with `database: ok`; with the container stopped, 503 after ~2 s while `/health` stays 200; recovers by itself after `docker compose start` | ✅ 2026-12-05 |
| Draft models on a throwaway database: 13 tables; UUID v7; uppercase email, duplicate email, wrong vector size, unknown status and deleting a role in use all rejected; deleting a user cascades to documents, versions, chunks and embeddings | ✅ 2026-12-06 |
| Draft Alembic setup on a throwaway database: upgrade, `check` (no drift), downgrade to empty, upgrade again; offline `--sql` mode | ✅ 2026-12-06 |
| `alembic upgrade head` on `knowrix`: 13 tables + `alembic_version`, pgvector 0.8.7, revision `5d4173b6cd21`, `alembic check` clean | ✅ 2026-12-06 |
| Integration tests skip cleanly when PostgreSQL is unreachable (port 1): 18 passed, 8 skipped | ✅ 2026-12-06 |
| After the test run, `knowrix_test` is gone and `knowrix` still has 0 roles | ✅ 2026-12-06 |
| Server without `--reload`, using `--loop asyncio:SelectorEventLoop`: `/health/ready` 200 | ✅ 2026-12-06 |

## Gaps

- No coverage measurement yet (add `pytest-cov` in Phase 19 if needed).
- No CI: tests run locally only until Phase 19. CI will need a PostgreSQL service for the
  integration tests.
- Only the users and roles repositories exist; tests for the other tables' repositories come
  with the phases that add them (4, 6, 7, 12, 14).
- Enum `CHECK`s, the vector-size `CHECK` and `SET NULL` rules were verified on a throwaway
  database but have no permanent automated test yet. Add them with the repositories that write
  those tables.
- `X-Request-ID` missing on 500 responses is a known gap, not covered by a test (KI-007).
