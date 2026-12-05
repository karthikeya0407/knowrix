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

## Configuration (`pyproject.toml`)

| Setting | Effect |
|---|---|
| `testpaths = ["tests"]` | Only `backend/tests` is searched |
| `pythonpath = ["."]` | Tests import `app` directly |
| `addopts = "-ra --strict-markers"` | Summary of non-passing tests; unknown markers are errors |
| `filterwarnings = ["error"]` | Any warning, including deprecations, fails the run |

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

## Gaps

- No coverage measurement yet (add `pytest-cov` in Phase 19 if needed).
- No integration tests against real services: none exist until Phase 2 (PostgreSQL).
- No CI: tests run locally only until Phase 19.
- `X-Request-ID` missing on 500 responses is a known gap, not covered by a test (KI-007).
