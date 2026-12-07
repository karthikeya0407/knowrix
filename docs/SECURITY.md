# Security

_Updated at the end of every backend phase. Last update: Backend Phase 2 (2026-12-07)._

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
| Database secrets | Password only in the two ignored `.env` files; `.env.example` files hold `change-me`; `alembic.ini` has no URL; the password is a `SecretStr` | TD-026 | `git check-ignore .env backend/.env`; staged diffs scanned before each commit |
| Database network | PostgreSQL published on `127.0.0.1:5432` only, not on the local network | `docker-compose.yml` | `docker ps` port column |
| Database startup | Compose refuses to start without `POSTGRES_PASSWORD` (`${...:?}`) | `docker-compose.yml` | Code review |
| SQL injection | All queries built with SQLAlchemy expressions; values are sent as bound parameters, never pasted into SQL | `app/repositories/` | Code review |
| Logs | `hide_parameters=True`: query values (emails, document text) never appear in database error messages or logs | `app/db/postgres.py` | Code review |
| Error responses | Database rule violations → 409 with a generic message; the constraint name is logged, not returned | `app/repositories/base.py` | `test_duplicate_email_raises_conflict` and 3 other integration tests |
| Error responses | Database outages → 503 with a generic message; only the exception type is logged | `_handle_database_unavailable` | `test_lost_database_connection_returns_503`, `test_full_connection_pool_returns_503` |
| Data integrity | Lowercase-only emails, unique emails, `RESTRICT` on roles in use, valid enum values and vector sizes enforced by PostgreSQL itself | Migration `5d4173b6cd21` | Integration tests (emails, roles); enum and vector checks verified once on a throwaway database, 2026-12-06 |
| Data integrity | A failed request rolls back everything it wrote | `app/db/session.py` | `test_failed_request_rolls_back_its_changes` |
| Unguessable IDs | UUID v7 primary keys instead of counting integers | TD-027 | `test_user_is_saved_with_database_defaults` |
| Test isolation | Tests use a separate `knowrix_test` database, never development data | `tests/integration/conftest.py` | Checked after the run: only `knowrix` remains, with 0 roles |

## Not yet implemented

These are planned and **must not** be assumed to exist:

| Control | Phase |
|---|---|
| Authentication (JWT access and refresh tokens), password hashing | 3 |
| Role-based access control, document ownership checks in every query | 3–4 |
| Writing audit events (the `audit_events` table exists since Phase 2) | 3, 18 |
| A least-privilege database user for the app (today it uses the owner account) | 20 |
| Database backups and encrypted connections (TLS) for a hosted database | 20 |
| Rate limiting on sensitive endpoints | 3, 16 |
| Upload validation: size limits, type verification, safe file names | 4 |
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
