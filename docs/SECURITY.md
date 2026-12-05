# Security

_Updated at the end of every backend phase. Last update: Backend Phase 1 (2026-12-05)._

## Security controls in place

| Area | Control | Where | Verified by |
|---|---|---|---|
| Secrets | `.env` and `.env.*` ignored by Git; only `.env.example` (no secrets) is committed | `.gitignore` | `git check-ignore backend/.env` |
| Secrets | Settings come from environment variables; nothing is hard-coded | `app/core/config.py` | Code review |
| Configuration | Invalid values (e.g. log level `LOUD`) stop startup | `Literal` types in `Settings` | Manual check, 2026-11-30 |
| Error responses | Unexpected errors return a generic message; no stack trace, exception text or file paths | `_handle_unexpected_error` | `test_unexpected_crash_returns_generic_500` |
| Error responses | Validation errors never echo the rejected input (it may be a password) | `_handle_validation_error` | `test_invalid_input_returns_422_without_echoing_the_input` |
| Readiness | Failed checks return only the exception type, never its message (hostnames, connection strings) | `_run_check` | `test_readiness_returns_503_when_database_is_down` |
| Log injection | Incoming `X-Request-ID` accepted only if it matches `[A-Za-z0-9._-]{1,64}` | `RequestContextMiddleware` | `test_unsafe_incoming_request_id_is_replaced` |
| Privacy | Access log records the path, never the query string | `RequestContextMiddleware` | Manual check, 2026-12-02 |
| Debug mode | `FastAPI(debug=True)` is never set, because it returns tracebacks | `app/main.py` | Code review |
| API surface | `/docs` and OpenAPI schema disabled in production | `create_app` | Manual check: both 404 in production, 2026-12-05 |
| CORS | Only configured origins (`http://localhost:5173`); credentials not allowed; explicit methods and headers | `create_app` | Manual check: preflight from an unlisted origin gets 400 with no allow-origin header |
| Dependencies | Only needed packages installed; versions locked in `uv.lock` | TD-015 | `uv tree` |
| Machine | Windows Smart App Control left on; tooling adapted instead (`python -m`) | TD-014, TD-016 | — |
| Git | Commits use the GitHub noreply email; public repo has push protection for secrets | TD-006 | `git log --format=%ae` |

## Not yet implemented

These are planned and **must not** be assumed to exist:

| Control | Phase |
|---|---|
| Authentication (JWT access and refresh tokens), password hashing | 3 |
| Role-based access control, document ownership checks | 3–4 |
| Rate limiting on sensitive endpoints | 3, 16 |
| Upload validation: size limits, type verification, safe file names | 4 |
| Audit events for security-relevant actions | 3, 18 |
| Security headers (HSTS, etc.) and HTTPS termination | 20 |
| Dependency vulnerability scanning in CI | 19 |
| Security and reliability test campaign | 18 |

Until Phase 3, the API has **no authentication**. It must only run on a developer machine
(Uvicorn binds to `127.0.0.1` by default).

## Rules for all phases

- Never commit secrets; add every new setting to `.env.example` with a safe placeholder.
- Never log passwords, tokens, API keys or private document contents.
- Never return stack traces or internal error messages to clients.
- Enforce authorization in the backend, never only in the frontend.
- Every security control gets a test.

## Reporting a problem

Open a GitHub issue without including secrets, and quote the `X-Request-ID` of the failing
request.
