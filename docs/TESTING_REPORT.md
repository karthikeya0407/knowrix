# Testing Report

_Updated at the end of every backend phase._

## Test suites (Phase 19)

| Kind (master instruction) | Where | Tests |
|---|---|---|
| Unit | `tests/test_*.py` (no database) | 298 |
| Integration | `tests/integration/` (real PostgreSQL) | 178 |
| API | every endpoint through HTTP with the test client (HTTPX-based), and the API contract snapshot `tests/test_api_contract.py` | throughout; 2 contract tests |
| Database | `integration/test_database.py` (constraints, delete rules, migrations match the models), the migration round trips of each phase | 10, plus migrations |
| Retrieval | `test_retrieval.py`, `test_fusion.py`, `test_rerank.py`, `test_text_search.py`, `integration/test_search.py`, `test_sparse_search.py`, `test_hybrid_search.py`, `test_retrieve.py` | 64 |
| Authentication | `test_security.py`, `integration/test_auth.py`, the token matrix in `test_security_audit.py` | 27 |
| Security | `integration/test_security_audit.py`, `test_files.py`, `test_hardening.py`, rate limits in `test_cache.py` and `test_limits.py` | 29 |
| Regression | the contract snapshot; the evaluation gate (`experiments/evaluation_gate.py`); the whole suite on every pull request | gate: 13 metrics, 100 questions |
| End to end | `integration/test_end_to_end.py` (one user's whole journey), the real Celery worker test, `test_observability.py` | 7 |

CI runs all of them on every push and pull request (`.github/workflows/ci.yml`), the evaluation
gate when retrieval or generation changes (`.github/workflows/evaluation.yml`).

## How to run

From `D:\dev\knowrix\backend`:

```powershell
uv run python -m pytest -v
uv run ruff check .
uv run ruff format --check .
```

`python -m pytest` is required on this machine because `pytest.exe` is blocked by Smart App
Control (KNOWN_ISSUES KI-005).

The 192 integration tests need PostgreSQL from `docker-compose.yml` (start Docker Desktop, then
`docker compose up -d` in `D:\dev\knowrix`). Without it they are **skipped**, not failed.
Since Phase 3 they also need `KNOWRIX_JWT_SECRET_KEY` in `backend/.env` (KNOWN_ISSUES KI-019).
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

## Backend Phase 3 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 in Docker, argon2-cffi 25.1.0,
PyJWT 2.15.1, email-validator 2.4.0.

| Run | Result |
|---|---|
| 2026-12-07, draft of the whole phase on a throwaway copy | 54 passed in 5.50 s |
| 2026-12-07, after each settings, security and repository step | 26 passed, then 27 (see below) |
| 2026-12-07, right after migration `839f67df9b62` | **20 passed, 6 failed**: the Phase 2 database tests created a role named `user` themselves, which now already exists (`uq_roles_name`). The tests were changed to use the seeded role; no app code changed |
| 2026-12-07, after that change | 27 passed in 2.20 s |
| 2026-12-07, with `test_security.py` | 39 passed in 2.32 s |
| 2026-12-07, final | **54 passed, 0 failed, 0 skipped, 0 warnings** in 5.46 s |
| 2026-12-07, fast tests only (`-m "not integration"`) | 30 passed, 24 deselected in 1.09 s |

### Test design added in Phase 3

- `tests/conftest.py`: the `settings` fixture sets a fake 40-character JWT secret, so the fast
  tests never read the real one.
- `tests/integration/test_auth.py` drives the real endpoints through HTTP against
  `knowrix_test`. These tests **commit** (the endpoints do), so each test uses a new random
  email; `knowrix_test` is deleted at the end of the run anyway.
- Three **test-only routes** exist only inside that test app: one guarded by
  `require_role("administrator")`, one that disables a user or changes their role, and one that
  lists audit actions.

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_security.py | `test_password_hash_is_argon2id_and_never_the_password` | Hash starts with `$argon2id$`; password text not in it | ✅ |
| test_security.py | `test_same_password_gets_a_different_hash_each_time` | Random salt | ✅ |
| test_security.py | `test_correct_password_is_accepted_and_wrong_one_rejected` | One changed capital letter is rejected | ✅ |
| test_security.py | `test_broken_hash_is_rejected_without_crashing` | Invalid stored hash → `False` | ✅ |
| test_security.py | `test_access_token_round_trip` | Token decodes to the same user ID | ✅ |
| test_security.py | `test_expired_access_token_is_rejected` | `AuthenticationError` | ✅ |
| test_security.py | `test_token_signed_with_another_key_is_rejected` | `AuthenticationError` | ✅ |
| test_security.py | `test_unsigned_token_is_rejected` | `alg: none` token → `AuthenticationError` | ✅ |
| test_security.py | `test_token_of_another_type_is_rejected` | `type: refresh` → `AuthenticationError` | ✅ |
| test_security.py | `test_garbage_token_is_rejected` | `not.a.token` → `AuthenticationError` | ✅ |
| test_security.py | `test_refresh_tokens_are_random_and_stored_as_hashes` | Two tokens differ; 64-character hash, stable, token not inside | ✅ |
| test_security.py | `test_short_secret_key_is_refused` | 9-character secret → `ValidationError` | ✅ |
| integration/test_database.py | `test_migrations_create_the_default_roles` | `user` and `administrator` exist after migrating | ✅ |
| integration/test_auth.py | `test_register_creates_a_user_without_exposing_the_password` | 201; email lowercased; role `user`; no "password" or "hash" in the response | ✅ |
| integration/test_auth.py | `test_register_twice_with_the_same_email_is_a_conflict` | 409 `conflict` | ✅ |
| integration/test_auth.py | `test_register_rejects_invalid_input` (2 cases) | Bad email, 10-character password → 422; password not echoed | ✅ ✅ |
| integration/test_auth.py | `test_login_returns_tokens_that_identify_the_user` | Uppercase email logs in; `bearer`, `expires_in` 900; `/me` returns the user | ✅ |
| integration/test_auth.py | `test_wrong_password_and_unknown_email_get_the_same_answer` | Both 401 with the same message; `WWW-Authenticate: Bearer` | ✅ |
| integration/test_auth.py | `test_disabled_account_cannot_log_in` | 401 | ✅ |
| integration/test_auth.py | `test_me_requires_a_valid_token` | No token and bad token → 401 | ✅ |
| integration/test_auth.py | `test_disabled_account_is_refused_even_with_a_valid_token` | 401 straight after disabling | ✅ |
| integration/test_auth.py | `test_refresh_rotates_the_refresh_token` | New refresh token; new access token works | ✅ |
| integration/test_auth.py | `test_reusing_an_old_refresh_token_ends_the_session` | Reused token 401; the newer token is revoked too | ✅ |
| integration/test_auth.py | `test_logout_revokes_the_refresh_token` | 204, then refresh → 401 | ✅ |
| integration/test_auth.py | `test_logout_with_an_unknown_token_still_succeeds` | 204 | ✅ |
| integration/test_auth.py | `test_role_guard_allows_administrators_only` | `user` → 403 `permission_denied`; after promotion → 200 | ✅ |
| integration/test_auth.py | `test_logins_are_recorded_in_the_audit_log` | `auth.registered`, `auth.login_failed`, `auth.login_succeeded` recorded | ✅ |

Changed: `_make_user` and `test_uppercase_email_is_rejected_by_the_database` use the seeded
`user` role. All 26 earlier tests still pass.

**Static checks:** `ruff check .`: all checks passed. `ruff format --check .`: 49 files
formatted. `alembic check`: no new upgrade operations.

### Manual verification (Backend Phase 3)

| Check | Result |
|---|---|
| Draft migration on a throwaway database: upgrade, `check` clean, downgrade, upgrade again | ✅ 2026-12-07 |
| Every file the user wrote compared by hash with the tested draft | ✅ all identical (after small paste fixes) |
| Secret in `backend/.env`: exactly one line, 64 hex characters, loaded by `Settings`; file ignored by Git (checked by length only) | ✅ 2026-12-07 |
| App starts with the secret; with the secret set to empty, startup stops with "Set KNOWRIX_JWT_SECRET_KEY (at least 32 characters) in backend/.env" | ✅ 2026-12-07 |
| `alembic upgrade head` on `knowrix`: `5d4173b6cd21 → 839f67df9b62`; roles `administrator` and `user` present; `refresh_tokens` empty | ✅ 2026-12-07 |
| Live server on port 8001, `/docs`: the user registered and logged in with a made-up test account. The development database then held 1 user, the events `auth.registered` and `auth.login_succeeded`, and 1 refresh token (hash only) | ✅ 2026-12-07 |
| `/me` through **Authorize** in `/docs` | Not confirmed separately (no status codes were reported); covered by `test_login_returns_tokens_that_identify_the_user` |
| Staged diff before the commit: no `.env` file, neither real secret, no key-like strings | ✅ 2026-12-07 |
| After the test run, `knowrix_test` is gone; the development database is unchanged by tests | ✅ 2026-12-07 |

## Backend Phase 4 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 in Docker, python-multipart 0.0.34.

| Run | Result |
|---|---|
| 2026-12-07, draft of the whole phase on a throwaway copy | Earlier draft runs **failed** twice for real reasons: FastAPI's own size limit answered a huge request with plain text instead of the JSON format (replaced, TD-044), and a file 1 byte over a test app's 50 KB limit was accepted (201) because endpoints read `.env` settings instead of the app's own (fixed, TD-048). Then 100 passed in 13.02 s; 100 passed in 12.55 s after two lint fixes |
| 2026-12-07, after the user's Steps 4.4 and 4.8 (existing tests only) | 54 passed in 5.85 s and 6.70 s: nothing broke |
| 2026-12-07, `tests/test_files.py` and `tests/test_storage.py` alone | 23 passed in 0.07 s; 6 passed in 0.14 s |
| 2026-12-07, final (user's run) | **100 passed, 0 failed, 0 skipped, 0 warnings** in 14.22 s |
| 2026-12-07, fast tests only (`-m "not integration"`) | 59 passed, 41 deselected in 1.56 s |

### Test design added in Phase 4

- `tests/test_files.py` and `tests/test_storage.py` need no database or server; storage tests
  use pytest's `tmp_path`, never the real upload folder. A `BrokenFile` imitates a connection
  that drops while the file is read.
- `tests/integration/test_documents.py` drives the real endpoints against `knowrix_test`, with
  a test app that has a **50 KB** upload limit and a temporary upload folder. Two test-only
  routes make a user an administrator and list audit actions.
- Ruff rule `ASYNC240` (blocking file checks in async code) is ignored in `tests/` only; it
  still applies to `app/`.

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_files.py | `test_file_names_lose_folders_and_control_characters` (8 cases) | `../../etc/passwd.txt` → `passwd.txt`; Windows paths; NUL and line breaks removed; `..`, empty and missing → `upload` | ✅ × 8 |
| test_files.py | `test_very_long_file_names_are_shortened_but_keep_their_extension` | 404 characters → 255, still `.pdf` | ✅ |
| test_files.py | `test_allowed_files_are_accepted` (4 cases) | `.PDF`, a real DOCX built in memory, UTF-8 text with non-English characters, Markdown; size and SHA-256 correct | ✅ × 4 |
| test_files.py | `test_wrong_types_and_disguised_files_are_refused` (7 cases) | `.exe`; no extension; program renamed `.pdf`; ZIP without `word/document.xml`; non-ZIP `.docx`; text with NUL; Latin-1 text | ✅ × 7 |
| test_files.py | `test_empty_file_is_refused` | `InvalidFileError` | ✅ |
| test_files.py | `test_file_over_the_limit_is_refused` | limit + 1 byte → `PayloadTooLargeError` | ✅ |
| test_files.py | `test_file_is_rewound_after_checking` | position 0 afterwards | ✅ |
| test_storage.py | `test_saved_file_can_be_found_under_its_key` | bytes read back unchanged | ✅ |
| test_storage.py | `test_delete_removes_the_file_and_its_empty_folder` | file and folder gone; a second delete is not an error; root kept | ✅ |
| test_storage.py | `test_keys_cannot_leave_the_upload_folder` (3 cases) | `../outside.pdf`, `doc/../../outside.pdf`, empty key → `ValueError`; nothing written outside | ✅ × 3 |
| test_storage.py | `test_failed_save_leaves_no_file_behind` | read error mid-save → folder empty, no `.part` file | ✅ |
| integration/test_documents.py | `test_upload_creates_a_document_with_its_first_version` | 201; title from the file name; version 1 with SHA-256 and size; no `storage_path` in the response; stored under a generated name in the document's folder | ✅ |
| integration/test_documents.py | `test_upload_needs_a_login` | 401 | ✅ |
| integration/test_documents.py | `test_upload_uses_the_given_title` | `title` form field used | ✅ |
| integration/test_documents.py | `test_bad_uploads_are_refused_and_nothing_is_stored` (4 cases) | `.exe` 415, disguised PDF 415, empty 422 `invalid_file`, limit + 1 byte 413; no file stored, no document created | ✅ × 4 |
| integration/test_documents.py | `test_huge_request_is_stopped_while_it_arrives` | request over limit + 64 KiB → 413 `payload_too_large` in the JSON format | ✅ |
| integration/test_documents.py | `test_path_in_the_file_name_cannot_escape_the_upload_folder` | `../../outside.pdf` → stored inside the folder, name shown as `outside.pdf` | ✅ |
| integration/test_documents.py | `test_users_only_see_their_own_documents` | the other user's list is empty | ✅ |
| integration/test_documents.py | `test_someone_elses_document_looks_like_it_does_not_exist` | get, status, new version and delete all 404; the owner still has it | ✅ |
| integration/test_documents.py | `test_administrators_can_see_every_document` | 200 for an administrator | ✅ |
| integration/test_documents.py | `test_list_is_paged_newest_first` | `limit=2&offset=1` → 2nd and 3rd newest; `total` 3 | ✅ |
| integration/test_documents.py | `test_new_versions_are_numbered_and_duplicates_refused` | version 2; same file again 409; `.txt` for a PDF 422 `invalid_file` | ✅ |
| integration/test_documents.py | `test_status_of_a_new_document_is_uploaded` | 200 `uploaded` | ✅ |
| integration/test_documents.py | `test_delete_removes_the_document_and_its_files` | 204; then 404; both version files gone | ✅ |
| integration/test_documents.py | `test_document_actions_are_recorded_in_the_audit_log` | the three `document.*` actions recorded | ✅ |

All 54 earlier tests still pass.

**Static checks:** `ruff check .`: all checks passed. `ruff format --check .`: 58 files
formatted. `alembic check`: no new upgrade operations (no migration was needed).

### Manual verification (Backend Phase 4)

| Check | Result |
|---|---|
| Every file the user wrote compared with the tested draft | ✅ all identical (two files needed `ruff format` to remove a trailing line of spaces) |
| `uv lock --check` after the `pyproject.toml` change | ✅ in sync |
| Live server on port 8001: the six document routes appear in the OpenAPI schema | ✅ 2026-12-07 |
| `/docs` with a new made-up test account: register 201, login 200 | ✅ 2026-12-07 (first attempts: 422 for a password under 12 characters; 401 "Not authenticated." until the token was entered with **Authorize**) |
| Upload of a small `.txt` file through `/docs` | ✅ 201. Database: 1 document (`text/plain`, `uploaded`), version 1 of 8 bytes with a 64-character hash, storage key inside the document's folder; audit `document.uploaded` with target and `{"version": 1}`; on disk `uploads/<document id>/<random id>.txt` |
| Upload of a picture through `/docs` | ✅ 415 `unsupported_file_type`; nothing stored |
| `GET /documents` through `/docs` | Not reported separately; covered by `test_users_only_see_their_own_documents` and `test_list_is_paged_newest_first` |
| Staged diff before the commit: no `.env`, `uploads` or `.vscode`; neither real secret; no tokens; no private email | ✅ 2026-12-07 |

## Backend Phase 5 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 in Docker, pdfplumber 0.11.11,
python-docx 1.2.0, beautifulsoup4 4.15.0.

| Run | Result |
|---|---|
| 2026-12-08, draft of the whole phase on a throwaway copy | The Phase 4 test `test_status_of_a_new_document_is_uploaded` **failed** for a real reason: its fake PDF (a header line only) was now processed and became `failed`. The Phase 4 tests switched to real PDFs from `tests/pdf_factory.py`, and the test now expects `ready`. Then **166 passed**; Ruff found three issues (a constant named like a password, a closure inside a loop, `%` formatting), all fixed |
| 2026-12-08, draft review | Two parser flaws found and fixed with new or changed tests before handing out any file: an HTML `<title>` outside `<head>` became content; equal neighbouring Word table cells were merged. `tests/test_parsers.py`: 29 passed |
| 2026-12-08, final (user's run) | **166 passed, 0 failed, 0 skipped** in 22.24 s |
| 2026-12-08, fast tests only (`-m "not integration"`) | 107 passed, 59 deselected in 1.38 s |

### Test design added in Phase 5

- `tests/pdf_factory.py` builds small, real PDFs in memory (text at chosen positions and font
  sizes, ruled tables, title and author, a password lock), so every PDF test knows exactly
  what the file contains and no binary test files live in the repository.
- `tests/test_cleaning.py` and `tests/test_parsers.py` need no database; Word files are built
  with python-docx, HTML and Markdown are inline strings.
- `tests/integration/test_ingestion.py` uploads through the real endpoints against
  `knowrix_test`. The test client waits for background tasks after each request, so a
  document is already processed when the upload call returns, and the tests are
  deterministic. Four test-only routes list a document's jobs, make a job look interrupted,
  list a document's audit events, and run a job ID directly.
- Restart recovery is tested by starting a second test client on the same app, which runs the
  startup code again.

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_cleaning.py | `test_ligatures_and_wide_characters_become_plain_letters` | "ﬁ" and full-width letters → plain | ✅ |
| test_cleaning.py | `test_invisible_and_control_characters_are_removed` | soft hyphen, zero-width space, BOM, NUL, bell | ✅ |
| test_cleaning.py | `test_spaces_are_collapsed_and_lines_trimmed`, `test_windows_line_endings_become_newlines`, `test_at_most_one_blank_line_is_kept` | whitespace rules | ✅ × 3 |
| test_cleaning.py | `test_words_split_at_the_end_of_a_line_are_joined`, `test_hyphens_before_a_capital_letter_or_number_are_kept` | "docu-/ments" joined; "Anglo-Saxon", "COVID-19" kept | ✅ × 2 |
| test_cleaning.py | `test_unwrap_joins_the_lines_of_a_paragraph` | lines joined with spaces | ✅ |
| test_cleaning.py | `test_page_numbers_are_recognised` (6 cases), `test_text_with_numbers_is_not_a_page_number` (3 cases) | "7", "- 7 -", "Page 7", "page 7 of 20", "7 / 20", "— 12 —" vs "Chapter 7", "7 reasons to read", "2026 Annual Report" | ✅ × 9 |
| test_cleaning.py | `test_lines_on_most_pages_are_repeated_even_with_different_numbers`, `test_short_documents_have_no_repeated_lines` | repeated-line rule; 1–2 pages keep everything | ✅ × 2 |
| test_parsers.py | `test_pdf_text_is_read_in_order_with_headings_paragraphs_and_tables` | heading, joined hyphenated paragraph, table, text below, pages 2 and 4, in order | ✅ |
| test_parsers.py | `test_pdf_blocks_remember_their_page_and_section` | page numbers and section per block | ✅ |
| test_parsers.py | `test_pdf_running_headers_and_page_numbers_are_removed` | 8 header and footer lines removed | ✅ |
| test_parsers.py | `test_pdf_metadata_and_pages_without_text` | 4 pages, title, author, page 3 without text, `needs_ocr` | ✅ |
| test_parsers.py | `test_pdf_without_any_text_needs_ocr`, `test_password_protected_pdf_is_refused`, `test_damaged_pdf_is_refused` (2 cases), `test_pdf_with_too_many_pages_is_refused` | `needs_ocr`, `encrypted_file`, `corrupt_file`, `too_large` with clear messages | ✅ × 5 |
| test_parsers.py | `test_word_headings_paragraphs_and_tables_in_order` | heading, paragraph, table, merged cell read once, equal neighbours both kept | ✅ |
| test_parsers.py | `test_word_metadata_and_no_page_headers` | title, author; page header not read | ✅ |
| test_parsers.py | `test_word_file_that_is_not_a_zip_is_refused`, `test_word_file_that_expands_too_much_is_refused`, `test_word_file_with_too_many_parts_is_refused` | `corrupt_file`; ZIP limits (KI-024) | ✅ × 3 |
| test_parsers.py | `test_html_keeps_the_visible_content_only`, `test_html_metadata`, `test_html_title_outside_a_head_is_not_content`, `test_html_without_a_title_uses_its_first_heading` | menus, scripts, forms, footers removed; inline tags kept in the sentence; title and author | ✅ × 4 |
| test_parsers.py | `test_markdown_headings_tables_code_and_links`, `test_markdown_sections_and_title`, `test_plain_text_paragraphs_are_split_at_blank_lines` | Markdown and text structure | ✅ × 3 |
| test_parsers.py | `test_text_that_is_not_utf8_is_refused`, `test_document_without_text_is_refused` (3 cases), `test_unknown_file_type_is_refused` | `corrupt_file`, `no_text` (not `needs_ocr`), unknown type | ✅ × 5 |
| test_parsers.py | `test_positions_point_into_the_whole_text`, `test_same_text_in_a_different_file_has_the_same_hash`, `test_every_block_kind_is_one_the_database_accepts` | positions, hash and counts; TXT and Markdown give the same hash | ✅ × 3 |
| integration/test_ingestion.py | `test_pdf_is_read_into_blocks_that_remember_page_and_section` | `ready`; 6 blocks with pages and section; headers gone; `page_count` 4 on the version | ✅ |
| integration/test_ingestion.py | `test_every_supported_format_is_read` (4 cases) | DOCX, HTML, Markdown, TXT → `ready`, right first block | ✅ × 4 |
| integration/test_ingestion.py | `test_unreadable_pdf_fails_with_a_reason_the_owner_can_act_on` (3 cases) | password, scanned, damaged → `failed` with the reason; content 409; job failed after 1 attempt; audit reason code | ✅ × 3 |
| integration/test_ingestion.py | `test_partly_scanned_pdf_is_ready_but_marked` | `ready`, `needs_ocr`, page 2 listed | ✅ |
| integration/test_ingestion.py | `test_processed_event_is_audited_without_any_document_text` | audit details are counts only; no document words | ✅ |
| integration/test_ingestion.py | `test_same_text_in_another_of_your_documents_is_pointed_out` | `duplicate_of` within one owner; another user's same text not compared | ✅ |
| integration/test_ingestion.py | `test_content_is_paged_in_reading_order` | `limit`, `offset`, `total`, positions | ✅ |
| integration/test_ingestion.py | `test_failed_document_can_be_processed_again` | too many pages → `failed`; limit raised; `/process` 202 → `ready`; 2 attempts; audit order | ✅ |
| integration/test_ingestion.py | `test_document_being_processed_cannot_be_started_again` | `/process` 409; `/content` 409 naming `processing` | ✅ |
| integration/test_ingestion.py | `test_jobs_stopped_by_a_restart_are_marked_failed_at_startup` | after a restart: `failed` with "restarted"; can be processed again | ✅ |
| integration/test_ingestion.py | `test_newest_version_decides_the_status_and_the_content` | version 2 content shown; a locked version 3 makes the document `failed`; jobs per version | ✅ |
| integration/test_ingestion.py | `test_missing_stored_file_fails_with_a_clear_reason` | file removed from disk → `failed`, "missing" | ✅ |
| integration/test_ingestion.py | `test_job_that_no_longer_exists_is_ignored` | an unknown job ID does nothing and does not crash | ✅ |

**Changed tests:** in `integration/test_documents.py` the test PDFs are now real one-page PDFs;
`test_status_of_a_new_document_is_uploaded` became
`test_status_shows_ready_once_the_text_has_been_read`; the someone-else's-document test also
checks `/content` and `/process` (6 actions, all 404). All 100 earlier tests still pass.

**Static checks:** `ruff check .`: all checks passed. `ruff format .`: 1 file reformatted (a
trailing line of spaces after pasting), 71 left unchanged. `alembic check`: no new upgrade
operations; `alembic current`: `5ae1e4bc35c6 (head)`.

### Manual verification (Backend Phase 5)

| Check | Result |
|---|---|
| Every file the user wrote compared with the tested draft | ✅ all 72 Python files identical (one needed `ruff format` for a trailing line of spaces) |
| Migration autogenerated by the user compared with the draft migration | ✅ identical apart from the header; `alembic upgrade head` applied to `knowrix` |
| Server start with the new startup recovery | ✅ "Application startup complete."; no warning (no unfinished jobs) |
| `/docs` login with a new made-up account | ✅ register 201, login 200 (first attempts 401 with a forgotten password for an older test account; then 401 on upload until the token was entered with **Authorize**) |
| Live server, checked by Claude with HTTP requests from a script (a throwaway account whose random password was never shown or kept) | ✅ 2026-12-08: a Markdown file → `ready`, 5 blocks with sections and positions, paging; a 3-page PDF → `ready`, 6 header and footer lines removed, table and page numbers kept; password-protected, scanned, damaged and empty files → `failed` with their reasons, `/content` 409; `/process` 202 → `ready` (2 attempts); someone else's document 404 on status, content and process; no login 401; database rows (blocks, jobs, text hashes) and audit details checked; all 7 check documents deleted (204, files and rows gone) |
| Staged diff before the commit: no `.env`, `uploads` or `.vscode`; neither real secret; no tokens; no private email | ✅ 2026-12-08 |

## Backend Phase 6 results

Windows 11, Python 3.12.10 (reinstalled on 2026-12-20, KNOWN_ISSUES KI-002), pytest 9.2.0,
PostgreSQL 18.7 in Docker. No new dependencies.

| Run | Result |
|---|---|
| 2026-12-08, draft of the whole phase on a throwaway copy | The draft tests found real problems before any file was handed out: wrong expected token counts in the first unit tests (words longer than 6 letters count as 2 tokens; the tests now use words of at most 6 letters), a semantic test where the minimum-distance rule skipped the real topic change (breaks are now chosen least-similar first), a preview test that sent an overlap not smaller than its size, a sentence splitter and a `tables_split` metric that took quadratic time (a test hung for more than 120 s), and `test_database.py` failing only in the full run (see below). All fixed; then **221 passed** and Ruff clean |
| 2026-12-09, user's run of the unit tests after writing `app/chunking/` | **44 passed** in 0.19 s |
| 2026-12-20, final (user's run) | **221 passed, 0 failed, 0 skipped** in 21.39 s |
| 2026-12-20, fast tests only (`-m "not integration"`) | 151 passed, 70 deselected in 1.26 s |

### Test design added in Phase 6

- `tests/test_chunking.py` needs no database: blocks are built in memory exactly as ingestion
  returns them. Sentences are made of words of at most 6 letters, so every sentence is exactly
  5 tokens and every expected chunk border can be worked out by hand.
- Rules that must hold for **every** strategy (exact slices, nothing over the size, all text
  covered, same input → same chunks) are parametrized over all four strategies, with and
  without metadata-awareness.
- `tests/integration/test_chunks.py` runs the real upload → processing → chunks path against
  `knowrix_test` with small chunks (40 tokens, 8 overlap), so a short test document still gives
  several chunks. A test-only route counts a version's chunks directly in the database, also
  after its document has been deleted.

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_chunking.py | `test_short_words_are_one_token_and_long_words_are_cut_every_six_letters`, `test_numbers_are_one_token_per_three_digits_and_punctuation_is_one_token_each`, `test_letters_outside_ascii_are_one_token_each`, `test_tokens_never_include_spaces_and_empty_text_has_none` | the `approximate-v1` rules (TD-063) | ✅ × 4 |
| test_chunking.py | `test_sentences_end_at_full_stops_question_and_exclamation_marks`, `test_abbreviations_initials_and_decimals_do_not_end_a_sentence`, `test_a_lowercase_word_after_a_full_stop_continues_the_sentence`, `test_quotes_after_the_full_stop_stay_with_the_sentence`, `test_wrapped_lines_are_not_sentence_ends_but_list_items_and_blank_lines_are` | the sentence splitter (TD-064) | ✅ × 5 |
| test_chunking.py | `test_hashing_embeddings_are_repeatable_and_similar_for_shared_words`, `test_text_with_only_common_words_has_an_empty_vector` | the stand-in embedder (TD-065) | ✅ × 2 |
| test_chunking.py | `test_impossible_sizes_and_overlaps_are_refused` (4 cases), `test_the_configuration_is_described_for_storage` | `ChunkingConfig` limits; the saved description | ✅ × 5 |
| test_chunking.py | `test_every_chunk_is_an_exact_slice_within_the_limit_and_all_text_is_covered` (8 cases), `test_the_same_input_always_gives_the_same_chunks` (4 cases), `test_no_blocks_give_no_chunks`, `test_blocks_out_of_order_are_refused` | rules for every strategy (TD-060) | ✅ × 14 |
| test_chunking.py | `test_fixed_chunks_have_exactly_the_size_and_share_exactly_the_overlap`, `test_recursive_keeps_paragraphs_whole_when_they_fit`, `test_recursive_cuts_a_paragraph_that_is_too_long_at_sentence_ends`, `test_sentence_chunks_contain_whole_sentences_even_across_paragraphs`, `test_a_sentence_bigger_than_a_chunk_is_cut_between_words`, `test_semantic_starts_a_new_chunk_where_the_topic_changes`, `test_sentence_strategy_ignores_topics_and_fills_chunks` | each strategy's own behaviour (TD-061, TD-065) | ✅ × 7 |
| test_chunking.py | `test_metadata_aware_chunks_never_mix_sections`, `test_a_heading_with_no_text_of_its_own_joins_the_next_section`, `test_a_table_that_fits_is_never_split_when_metadata_aware`, `test_a_table_that_is_too_big_is_cut_between_rows`, `test_chunks_remember_their_pages_section_and_kinds_of_blocks` | metadata-awareness and chunk metadata (TD-062) | ✅ × 5 |
| test_chunking.py | `test_metrics_describe_sizes_overlap_and_section_crossings`, `test_metrics_notice_chunks_that_end_inside_a_sentence` | the metrics used by the preview and Experiment D | ✅ × 2 |
| integration/test_chunks.py | `test_processing_splits_the_text_into_chunks_that_point_back_to_it` | chunks made while processing; `chunking` description; exact slices of the `/content` text; ≤ 40 tokens; sections never mixed; the table whole; `chunk_count` in the metadata | ✅ |
| integration/test_chunks.py | `test_pdf_chunks_know_their_pages` | a 3-page PDF: `page_number` 1, `pages` [1, 2, 3] | ✅ |
| integration/test_chunks.py | `test_chunks_are_paged` | `limit`, `offset`, `total` | ✅ |
| integration/test_chunks.py | `test_processing_again_replaces_the_chunks`, `test_failed_processing_removes_the_old_chunks`, `test_deleting_a_document_deletes_its_chunks` | chunks follow the document's life (TD-067); 409 once failed | ✅ × 3 |
| integration/test_chunks.py | `test_preview_tries_other_settings_without_changing_the_stored_chunks` | fixed 32-token preview: exact sizes, metrics, one page of 3; stored chunks unchanged | ✅ |
| integration/test_chunks.py | `test_preview_refuses_impossible_settings` (3 cases) | overlap = size, size 8, unknown strategy → 422 | ✅ × 3 |
| integration/test_chunks.py | `test_chunks_of_someone_elses_document_are_not_found` | another user: 404 on chunks and preview; no login: 401 | ✅ |

**Changed tests:** `integration/test_ingestion.py`: the audit details of `document.processed`
now include `"chunks": 1` (still no document text). `integration/test_database.py`:
`test_deleting_a_user_deletes_their_documents` counted every document in the test database
and failed in the full run, because the chunk tests leave documents behind; it now counts
only its own user's documents. All 166 earlier tests still pass.

**Static checks:** `ruff format .`: 82 files left unchanged. `ruff check .`: all checks
passed. `alembic check`: no new upgrade operations; `alembic current`: `5ae1e4bc35c6 (head)`.

### Manual verification (Backend Phase 6)

| Check | Result |
|---|---|
| Every file the user wrote compared with the tested draft | ✅ all 36 files identical (2026-12-20). Three needed a second try: the first `.env.example` save had not reached the disk; a hand edit of `test_database.py` lost a line break and then a bracket (fixed by copying the tested file); and the step-18 tests were pasted into `tests/test_chunking.py` instead of a new `test_chunks.py` (found by the final comparison; both files restored from the tested copies) |
| Experiment D part 1 run by the user | ✅ 24 rows; over limit 0 and coverage 100% in all; same patterns as the recorded run (EXPERIMENT_LOG EXP-D-1) |
| Live server on port 8001, checked by Claude with HTTP requests from a script (a throwaway account whose random password was never shown or kept) | ✅ 2026-12-20: a two-section Markdown handbook → `ready`; `GET /chunks` 200 with 2 chunks (one per section, the table whole, positions 0–176 and 178–309) and the default `chunking` description; fixed 32-token preview 200 (3 chunks, max 32, coverage 1.0, 1 section crossing); stored chunks unchanged afterwards; overlap = size → 422; another user 404; no login 401; delete 204, then chunks 404 |
| Staged diff before the commit: no `.env`, `uploads` or `.vscode`; no real secret value; no tokens; no private email | ✅ 2026-12-20 (the scan script was first found to skip staged files and was fixed; the one match, the public environment name, is not a secret) |

## Backend Phase 7 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 with pgvector 0.8.7 in Docker.
New dependency: `fastembed` 0.10.0 (with `onnxruntime` 1.32.0, `tokenizers`, `numpy`).
Everything in this phase was written, run and checked by Claude (the user's instruction of
2026-12-20).

| Run | Result |
|---|---|
| 2026-12-20, first full run with embedding in ingestion | 1 failure: the stand-in model gave an all-zero vector for a text of only common words ("One. Two."), which the new checks rightly refused. Fixed in the stand-in (one fixed direction per text when no word counts); the real model never gives zeros |
| 2026-12-20, new integration tests, first run | 2 problems in the tests themselves: an "unreadable newer version" was refused at upload (415), so the test now marks a document as processing directly; and the index test asked for an async fixture without `@pytest.mark.anyio`. Then the `EXPLAIN` test: `prefix_with` put `EXPLAIN` after `SELECT`, and with few rows PostgreSQL sorted instead of using the index, so the test compiles the real query, sends the vector as text and disables sorting |
| 2026-12-20, full suite | Collection error: two files named `test_embeddings.py` (unit and integration). The unit file is now `test_embedding_engine.py` |
| 2026-12-20, final | **249 passed, 0 failed, 0 skipped** in 27.62 s (33.45 s in the last run before the commit) |
| 2026-12-20, fast tests only (`-m "not integration"`) | 168 passed, 81 deselected in 3.49 s |

### Test design added in Phase 7

- Tests never download a model. Both test settings use `embedding_provider="hashing"`, the
  stand-in model (256 dimensions). The one test of the real model
  (`test_default_model_embeds_related_texts_closer_together`) is **skipped** when bge-small is
  not already in `backend/.models`; it ran (and passed) on this machine.
- `tests/integration/test_embeddings.py` adds test-only routes that read stored vectors (count,
  model, version, length) straight from the database, run the backfill, change a document's
  status, and call `EmbeddingRepository.nearest`, so the real repository code is tested
  through the app's own sessions.
- Model failures are tested with two small subclasses of the stand-in: one returns vectors one
  value too short, one cannot be loaded.
- The HNSW index is checked twice: its definition in `pg_indexes`, and the planner choosing it
  for the real `nearest_query` (compiled by SQLAlchemy, then `EXPLAIN`ed).

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_embedding_engine.py | `test_vectors_are_scaled_to_length_one`, `test_unusable_vectors_are_refused` (5 cases), `test_items_are_split_into_batches_in_order` | vector checks: count, size, NaN, infinity, all zeros; normalising; batching (TD-073) | ✅ × 7 |
| test_embedding_engine.py | `test_stand_in_model_is_repeatable_and_has_its_own_spec`, `test_stand_in_model_never_returns_a_zero_vector`, `test_chunking_can_use_any_embedding_model` | the stand-in model and the chunking adapter | ✅ × 3 |
| test_embedding_engine.py | `test_index_name_comes_from_the_model_name`, `test_migration_creates_exactly_the_index_the_helper_describes`, `test_index_sql_quotes_the_model_name_and_checks_the_size` | index names and SQL; the migration's SQL equals the helper's (TD-071) | ✅ × 3 |
| test_embedding_engine.py | `test_settings_choose_the_model`, `test_default_settings_use_the_small_bge_model`, `test_unsupported_model_is_reported_on_first_use_not_at_startup` | the factory and settings (TD-072) | ✅ × 3 |
| test_embedding_engine.py | `test_default_model_embeds_related_texts_closer_together` | the real bge-small: 384 dimensions, a 40-character revision as version, limit 512, related sentences closer than unrelated ones, token counts not cut at the limit | ✅ (skips without the model files) |
| integration/test_embeddings.py | `test_every_chunk_gets_one_vector_of_length_one` | one vector per chunk, model, version, size, length 1 | ✅ |
| integration/test_embeddings.py | `test_embedding_status_reports_the_model_and_the_counts`, `test_embedding_status_follows_the_document_rules` | `GET /embeddings` body; another user 404, no login 401, unknown 404 | ✅ × 2 |
| integration/test_embeddings.py | `test_processing_again_replaces_the_vectors`, `test_deleting_a_document_deletes_its_vectors` | vectors follow the chunks | ✅ × 2 |
| integration/test_embeddings.py | `test_document_fails_with_a_clear_reason_when_it_cannot_be_embedded` (2 cases) | wrong-size vectors and a model that cannot load → `failed` with `embedding_failed`'s message; no chunks left without vectors | ✅ × 2 |
| integration/test_embeddings.py | `test_backfill_embeds_older_documents_after_a_model_change` | new model version → `complete: false` → backfill → complete, `backfilled: true`; a second run does nothing; `--prune` leaves only the new version (TD-074) | ✅ |
| integration/test_embeddings.py | `test_search_finds_the_closest_chunk_within_the_callers_documents`, `test_search_uses_only_the_newest_version_of_ready_documents` | nearest chunks ordered by distance; another user's documents never found; document and content-type filters; old versions and documents that are not ready left out | ✅ × 2 |
| integration/test_embeddings.py | `test_vector_index_exists_and_is_used_for_the_default_model` | the HNSW index definition; the planner uses it for the search query | ✅ |

**Changed tests:** both test settings choose the stand-in model; `integration/test_ingestion.py`
passes the app's model to its job route, and the audit details of `document.processed` now
include `"embedded": 1`. All 221 earlier tests still pass.

**Static checks:** `ruff format --check .`: 95 files already formatted. `ruff check .`: all
checks passed. `alembic check`: no new upgrade operations; `alembic current`:
`72fe9ed984fc (head)`; the migration was also downgraded and applied again on the development
database.

### Manual verification (Backend Phase 7)

| Check | Result |
|---|---|
| Live server on port 8001 with the **real** model, checked by Claude with HTTP requests from a script (a throwaway account whose random password was never shown or kept) | ✅ 2026-12-20: `docs/ARCHITECTURE.md` uploaded as Markdown → `ready` in 2.2 s (model loaded on first use); `GET /embeddings` 200: `BAAI/bge-small-en-v1.5`, 384 dimensions, revision `aa8f8b060e…`, 7 chunks, 7 embedded, complete, 0 truncated, 1 model; a semantic preview with the real model 200 (12 chunks); another user 404; no login 401; delete 204, then 404. The server log had no errors; the three warnings are the expected 404/401 answers |
| Backfill command on the development database | ✅ runs and reports "0 chunks embedded in 0 documents" (its only document was uploaded before Phase 5 and never processed) |
| Experiment E part 1 and the vector index benchmark | ✅ recorded in EXPERIMENT_LOG EXP-E-1 and PERFORMANCE_REPORT |
| Staged diff before the commit: no `.env`, `.models` or `.vscode`; no real secret value; no tokens; no private email | ✅ 2026-12-20 (two matches, the public environment name and log format, are setting words, not secrets) |

## Backend Phase 8 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 with pgvector 0.8.7 in Docker.
No new dependencies. Built, run and checked by Claude.

| Run | Result |
|---|---|
| 2026-12-20, new unit tests, first run | 2 failures, both mistakes in the tests: hand-counted character positions were off by one (the test now compares the matched text), and a case expected 60% overlap to be "not covered" although the rule is "at least half". The corpus test was skipped because `git archive` ran in `backend/` instead of the repository root; fixed, it now runs |
| 2026-12-20, search integration tests, first run | **9 passed** |
| 2026-12-20, full suite | **278 passed, 0 failed, 0 skipped** in 38.13 s |
| 2026-12-20, end-to-end evaluation on the live server | 23 uploads in a row: uploads answered 503 after 30 s and processing runs failed (connection pool exhausted, KNOWN_ISSUES Bugs). Claude wrote `test_a_request_returns_its_connection_before_background_work_starts` first; it **failed** (1 connection still checked out), then passed after the fix (TD-078) |
| 2026-12-20, full suite after the fix | **279 passed, 0 failed, 0 skipped** in 37.29 s |
| 2026-12-20, service evaluation rerun | 23 documents ready in 39.8 s, 135 searches, 0 errors; metrics identical to exact search (EXP-E-2) |
| 2026-12-20, live check (real model) | upload → ready; best chunk first (score 0.714); another user gets 0 results, also when naming the document's ID; no login 401; unknown field 422; delete 204; the question text is not in the server log |

### Test design added in Phase 8

- `tests/test_retrieval.py` checks every metric against values worked out by hand
  (including NDCG with `1/log2(rank + 1)`), the evidence rules (white space ignored, quotes
  found exactly once, at least half of a passage covered), and request validation.
- `test_every_evidence_quote_is_in_the_pinned_corpus` exports `docs/` from the commit the
  question set names (`git archive`), reads it with the real pipeline and locates all 73
  quotes, so the questions can never silently drift from their corpus. It skips only when
  git or the commit is missing.
- `tests/integration/test_search.py` runs upload → processing → embedding → `POST /search`
  against `knowrix_test` with the stand-in model, two documents per user (Markdown and
  text) and small chunks, and a test-only route that makes a user an administrator.

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_retrieval.py | `test_precision_counts_relevant_results_in_the_top_k`, `test_recall_is_the_share_of_relevant_items_found`, `test_reciprocal_rank_uses_the_first_relevant_result`, `test_ndcg_rewards_relevant_results_near_the_top`, `test_mean_is_rounded_and_empty_is_zero` | the metric definitions and their input checks | ✅ × 5 |
| test_retrieval.py | `test_quotes_are_found_whatever_the_line_breaks`, `test_every_quote_must_occur_exactly_once_in_its_file`, `test_a_result_covers_evidence_when_it_holds_at_least_half_of_it`, `test_question_scores_worked_out_by_hand`, `test_scores_are_averaged_over_questions`, `test_a_dataset_with_repeated_ids_is_refused` | evidence matching and scoring (TD-076) | ✅ × 6 |
| test_retrieval.py | `test_the_question_set_is_well_formed`, `test_every_evidence_quote_is_in_the_pinned_corpus` | the dataset file and its corpus | ✅ × 2 |
| test_retrieval.py | `test_cosine_distance_becomes_a_score_from_zero_to_one` (5 cases), `test_search_requests_are_checked` | scores; 9 invalid requests | ✅ × 6 |
| test_embedding_engine.py | `test_the_query_prefix_setting_reaches_the_model` | `KNOWRIX_EMBEDDING_QUERY_PREFIX` reaches `FastEmbedModel` | ✅ |
| integration/test_search.py | `test_search_returns_the_closest_chunks_with_their_source` | best chunk from the right document; every field; ranks 1..n; scores falling, within 0–1; model and timings | ✅ |
| integration/test_search.py | `test_top_k_limits_the_results_and_has_a_server_default`, `test_low_scores_can_be_left_out`, `test_filters_limit_documents_and_file_types` | `top_k`, the default, `min_score`, document and type filters, an unknown document ID | ✅ × 3 |
| integration/test_search.py | `test_users_only_find_their_own_documents_and_administrators_find_all`, `test_deleted_documents_are_no_longer_found`, `test_search_with_nothing_uploaded_finds_nothing` | access filtering and scope | ✅ × 3 |
| integration/test_search.py | `test_search_needs_a_login_and_a_valid_request`, `test_search_answers_503_when_the_model_cannot_be_loaded` | 401, 6 × 422, 503 with the fixed message | ✅ × 2 |
| integration/test_database.py | `test_a_request_returns_its_connection_before_background_work_starts` | no pooled connection is checked out when a request's background task runs, also after a commit and a further read (TD-078) | ✅ |

**Changed tests:** none. All 249 earlier tests still pass. 30 new tests, 279 in total.

## Backend Phase 9 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 with pgvector 0.8.7 in Docker.
No new dependencies. Built, run and checked by Claude.

| Run | Result |
|---|---|
| 2026-12-20, new unit tests | **26 passed** (text search and the extended retrieval tests) |
| 2026-12-20, sparse integration tests, first run | 1 failed, 8 passed: `test_rare_words_count_more_than_common_ones` expected the chunk with the rare word first, but with 40-token chunks a heading-only chunk ("Holidays", 1 token) won through BM25's length normalisation. The test now compares four one-chunk documents of the same length; the effect is recorded as KNOWN_ISSUES KI-049 |
| 2026-12-20, full suite | **295 passed, 0 failed, 0 skipped** in 41.75 s; again 41.63 s after the `ts_filter` change |
| 2026-12-20, migration | upgrade, downgrade, upgrade on the development database; `alembic check` clean |
| 2026-12-20, Experiment A on the live server | 23 documents, 4 × 70 × 3 searches, 0 errors; the API reproduces EXP-A-1 exactly; rerun after the `ts_filter` change: identical metrics |
| 2026-12-20, live check | code `TRV-204` found first; quoted phrase returns only exact matches; another user 0 results (also by document ID); no login 401; `min_score` with sparse 422; operator-only query 200; delete 204; neither the question, its normalised word nor the phrase in the server log |

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_text_search.py | `test_phrases_are_the_text_in_double_quotes` | phrases found, empty and unclosed quotes ignored | ✅ |
| test_text_search.py | `test_words_are_quoted_so_no_character_is_an_operator` (4 cases) | `'`, `\`, `& \| ! : *` written as text | ✅ × 4 |
| test_text_search.py | `test_any_word_matches_with_or`, `test_migration_creates_exactly_the_functions_the_module_describes` | OR query text; migration SQL = module SQL | ✅ × 2 |
| integration/test_sparse_search.py | `test_exact_names_and_codes_are_found_first` | a setting name and a decision code ranked first; response fields, ranking, timings; ranks 1..n; scores falling and above 0 | ✅ |
| integration/test_sparse_search.py | `test_rare_words_count_more_than_common_ones` | BM25 word rarity with equal counts and lengths | ✅ |
| integration/test_sparse_search.py | `test_quoted_phrases_must_appear_word_for_word` | a scattered "holiday … paid" is found loosely, not by `"paid holiday"` | ✅ |
| integration/test_sparse_search.py | `test_questions_without_searchable_words_find_nothing` | stop words only → no results; 5 operator-heavy queries answer 200 | ✅ |
| integration/test_sparse_search.py | `test_filters_versions_and_deletion_limit_what_is_found` | document and type filters; a new version without the code removes it from results; deleted documents vanish | ✅ |
| integration/test_sparse_search.py | `test_users_only_find_their_own_documents_and_scores_ignore_others` | isolation; scores identical before and after another user uploads matching text; administrators see all | ✅ |
| integration/test_sparse_search.py | `test_min_score_and_unknown_retrievers_are_refused` | 422 for `min_score` with sparse and for `hybrid`; 401 without login | ✅ |
| integration/test_sparse_search.py | `test_the_database_makes_identifiers_searchable`, `test_keyword_matches_can_use_the_gin_index` | the SQL functions' output; the planner can use `ix_chunks_search_vector` for `@@` | ✅ × 2 |

**Changed tests:** `test_search_requests_are_checked` (2 more invalid requests: unknown
retriever, `min_score` with sparse), `test_the_question_set_is_well_formed` and
`test_every_evidence_quote_is_in_the_pinned_corpus` (also the 25 keyword questions and their
35 quotes). 16 new tests, 295 in total; all 279 earlier tests still pass.

## Backend Phase 10 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 with pgvector 0.8.7 in Docker.
No new dependencies. Built, run and checked by Claude.

| Run | Result |
|---|---|
| 2026-12-20, fusion unit tests, first run | **9 passed** |
| 2026-12-20, hybrid integration tests, first run | **5 passed** |
| 2026-12-20, full suite | **309 passed, 0 failed, 0 skipped** in 57.24 s (an API server ran at the same time) |
| 2026-12-20, Experiment G (fusion variants) | 140 searches (70 questions × dense and sparse, top 50) on the live server, 23 fusion variants offline |
| 2026-12-20, Experiment B (service) | 2 runs × 3 retrievers × 70 questions × 3 rounds, 0 errors; hybrid reproduces the offline variant (one run differed by one rank on one question, KI-053) |
| 2026-12-20, live check | the chunk answering both halves of a question first (ranked 1 by both retrievers, score 2/61); weighted fusion; another user 0 results (also by ID); no login 401; both weights 0 → 422; question absent from the server log |

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_fusion.py | `test_rrf_adds_one_over_k_plus_rank_from_each_list` | RRF scores by hand; deterministic order for ties | ✅ |
| test_fusion.py | `test_duplicates_become_one_result_with_every_source`, `test_a_list_repeating_an_item_counts_its_best_place_once` | duplicate merging and `sources` | ✅ × 2 |
| test_fusion.py | `test_weights_and_k_change_the_order`, `test_bad_fusion_settings_are_refused` | weights, k = 0; missing or negative weights, negative k, unknown method | ✅ × 2 |
| test_fusion.py | `test_scores_are_normalised_within_one_list`, `test_weighted_fusion_sums_normalised_scores`, `test_empty_lists_fuse_to_nothing` | min-max normalisation and weighted fusion by hand | ✅ × 3 |
| test_fusion.py | `test_hybrid_requests_are_checked` | 9 invalid hybrid requests | ✅ |
| integration/test_hybrid_search.py | `test_hybrid_fuses_both_retrievers_with_rrf` | response fields; no duplicates; every `sources` rank equals that retriever's own rank from `POST /search`; every score equals Σ 1/(60 + rank) | ✅ |
| integration/test_hybrid_search.py | `test_fusion_can_be_configured_per_request` | weighted method (scores 0–2); `rrf_k` and candidates; dense weight 0 skips dense and gives exactly the keyword order | ✅ |
| integration/test_hybrid_search.py | `test_hybrid_keeps_the_visibility_rule_and_filters` | filters; isolation; administrators; deleted documents | ✅ |
| integration/test_hybrid_search.py | `test_hybrid_requests_are_checked`, `test_hybrid_answers_503_when_the_model_cannot_be_loaded` | 6 × 422, 401; stop-word question still answered by dense; 503 with the fixed message | ✅ × 2 |

**Changed tests:** none. 14 new tests, 309 in total; all 295 earlier tests still pass.

## Backend Phase 11 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 with pgvector 0.8.7 in Docker.
No new dependencies (fastembed already provides cross-encoders). Built, run and checked by
Claude.

| Run | Result |
|---|---|
| 2026-12-21, new tests, first run | **13 passed** (8 unit including the real downloaded reranker, 5 end-to-end) |
| 2026-12-21, full suite | **322 passed, 0 failed, 0 skipped** in 56.72 s |
| 2026-12-20/21, Experiments C and H | 7 models × 70 questions × 20–39 candidates scored, latency on 24 questions; an 8th model stopped unfinished (no result recorded) |
| 2026-12-21, end to end | 2 retrievers × 70 questions × 3 rounds on the live server, 0 errors |
| 2026-12-21, live check | answering chunk first (reranker score 3.06; the other chunk −11.4); switch off works; another user 0 results (also by ID); no login 401; choosing a model in the request 422; question absent from the server log |

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_rerank.py | `test_candidates_are_reordered_by_the_reranker_and_cut_to_top_k` | order by score, ties keep fused order, top K, `sources["hybrid"]`, `reranking`, timing keys, candidates asked for | ✅ |
| test_rerank.py | `test_at_least_top_k_candidates_are_fetched_and_reranking_can_be_off` | max(candidates, top_k); switched off returns the hybrid order | ✅ |
| test_rerank.py | `test_the_stand_in_scores_the_share_of_question_words_present`, `test_quantized_models_are_registered_once`, `test_a_model_that_cannot_be_loaded_raises_rerank_error`, `test_settings_choose_the_reranker` | stand-in, registration, loading errors (and no load for nothing to score), factory | ✅ × 4 |
| test_rerank.py | `test_retrieve_requests_are_checked` | 6 invalid requests | ✅ |
| test_rerank.py | `test_the_real_reranker_prefers_the_passage_that_answers` | the real int8 model ranks the answering sentence above an unrelated one (skipped when not downloaded) | ✅ |
| integration/test_retrieve.py | `test_retrieve_reranks_the_hybrid_candidates` | response fields; scores falling; every result's fused rank equals `POST /search/hybrid`'s | ✅ |
| integration/test_retrieve.py | `test_reranking_can_be_switched_off_or_limited` | off = the hybrid order; candidate limit respected | ✅ |
| integration/test_retrieve.py | `test_retrieve_keeps_the_visibility_rule_and_filters` | filters; another user's documents never appear | ✅ |
| integration/test_retrieve.py | `test_retrieve_requests_are_checked`, `test_retrieve_answers_503_when_the_reranker_cannot_be_used` | 4 × 422, 401; a broken reranker gives 503, and switched off still answers | ✅ × 2 |

**Changed tests:** both conftests now choose the word-overlap stand-in reranker (no download
in tests). 13 new tests, 322 in total; all 309 earlier tests still pass.

## Backend Phase 12 results

Windows 11, Python 3.12.10, pytest 9.2.0, PostgreSQL 18.7 with pgvector 0.8.7 in Docker.
New dependency: `anthropic` 2.23.0. Built, run and checked by Claude. **No request reached the
real model** (no API key yet, KNOWN_ISSUES KI-057): every test uses the stand-in provider or a
stub of the SDK.

| Run | Result |
|---|---|
| 2026-12-21, generation unit tests, first run | **12 passed** |
| 2026-12-21, chat integration tests, first run | 1 failed, 6 passed: the test read the chunk list under the wrong field name (`items` instead of `chunks`), then looked chunks up by an ID the response does not contain. Fixed in the test (chunks matched by position, quote compared exactly); the code was right |
| 2026-12-21, missing credentials | a request without credentials raised a plain `TypeError` from the SDK (before sending anything), which would have been a 500. Now a configuration error and a 503; a new test checks it against a closed local port |
| 2026-12-21, full suite | **342 passed, 0 failed, 0 skipped** in 59.66 s (117 against PostgreSQL) |
| 2026-12-21, migration `2b4cc2151ef0` | upgrade, downgrade, upgrade; `alembic check` clean |
| 2026-12-21, live check (stand-in model) | cited answer; streamed answer over HTTP (22 events, `sources` … `done`); follow-up in the same conversation; another user: list empty, read 404, continue 404; no login 401; after deleting the document the citation keeps its quote (`chunk_id` null); question absent from the log |
| 2026-12-21, live check (Claude provider, no credentials, SDK pointed at a closed local port) | 503 with the fixed message; the log names the missing credentials; nothing sent |

### New tests

| File | Test | Checks | Result |
|---|---|---|---|
| test_generation.py | `test_context_skips_duplicates_and_overlaps_and_keeps_the_order`, `test_context_stays_within_the_token_budget` | deduplication, overlap rule, order, budget | ✅ × 2 |
| test_generation.py | `test_every_chunk_becomes_a_citable_document_before_the_question` | document blocks, citations enabled, title and context, history as plain text, the not-found sentence and data-not-instructions rule in the prompt | ✅ |
| test_generation.py | `test_valid_citations_are_ranked_and_placed_in_the_document_and_the_answer`, `test_citations_that_do_not_match_their_document_are_dropped`, `test_uncited_claims_make_an_answer_partially_supported`, `test_not_found_refused_and_truncated_answers` | ranks, absolute positions, answer spans, rejected citations, every status | ✅ × 4 |
| test_generation.py | `test_cost_is_worked_out_from_the_price_list` | cost by hand, cache prices, unknown models | ✅ |
| test_generation.py | `test_the_stand_in_cites_the_first_sentence_and_reacts_to_triggers` | the stand-in's events and triggers | ✅ |
| test_generation.py | `test_the_claude_provider_streams_and_parses_the_final_message` | request sent to the SDK (model, effort, limits, fallback beta, no sampling parameters), stream events, final message parsing (thinking skipped, citations, usage, request ID) | ✅ |
| test_generation.py | `test_claude_errors_become_unavailable_or_configuration_errors`, `test_missing_credentials_fail_locally_as_a_configuration_error` | timeout and 529 → unavailable, 401 → configuration; no fallback beta when switched off; no credentials → configuration error, nothing sent | ✅ × 2 |
| test_generation.py | `test_chat_requests_are_checked` | 3 invalid requests | ✅ |
| integration/test_chat.py | `test_an_answer_cites_its_source_and_is_saved` | status, model, usage, cost, timings; the quote is exactly at its positions in the cited chunk; answer span; sources; saved conversation, messages and citations | ✅ |
| integration/test_chat.py | `test_follow_up_questions_get_the_earlier_exchange` | the model receives the earlier question and answer; message count | ✅ |
| integration/test_chat.py | `test_answers_say_when_they_are_not_found_unsupported_or_refused` | not found, partially supported, refused; no model call without context (cost 0) | ✅ |
| integration/test_chat.py | `test_answers_can_stream_as_server_sent_events` | event order, streamed text equals the final answer, saved | ✅ |
| integration/test_chat.py | `test_conversations_are_private`, `test_chat_requests_are_checked` | 404s for another user; 422 × 3, 401, unknown conversation 404 | ✅ × 2 |
| integration/test_chat.py | `test_a_model_that_cannot_answer_gives_503_and_saves_nothing` | 503 JSON; stream `error` event; no messages saved | ✅ |

**Changed tests:** both conftests now choose the stand-in language model (no network, no
cost). 20 new tests, 342 in total; all 322 earlier tests still pass.

## Backend Phase 13 results

Same environment as Phase 12; no new dependency. Built, run and checked by Claude; no request
reached the real model (KNOWN_ISSUES KI-057).

| Run | Result |
|---|---|
| 2026-12-21, existing tests against the new code | 1 failed (it expected prompt `answer-v1`; now compares with `PROMPT_VERSION`), then **342 passed** |
| 2026-12-21, new integration tests, first run | 2 failed, 6 passed: the tests assumed one chunk per document. Fixed in the tests |
| 2026-12-22, full suite with PostgreSQL stopped | 248 passed, 125 skipped: **not counted**; Docker was started and the suite run again |
| 2026-12-22, live check | found a bug: a quote ending its sentence pulled the next sentence into `passage`. Fixed, with a test |
| 2026-12-22, full suite | **373 passed, 0 failed, 0 skipped** (125 against PostgreSQL) |
| 2026-12-22, migration `9c12ae2e48ac` | upgrade, downgrade, upgrade on a temporary database; `alembic check` clean |
| 2026-12-22, live check (stand-in model, real reranker) | contradiction between two policies reported with the newer source; two off-topic questions withheld without a model call; a draft with a false citation withheld; no question words in the log |

### New tests

| File | Checks | Result |
|---|---|---|
| test_evidence.py (23 cases) | question words, word forms, evidence levels, cut-off validation, abstention reasons before and after the model, conflicts (amounts, money, negation, identifiers, same document, limit), citation passages, upload dates in the prompt | ✅ |
| integration/test_abstention.py (8) | sufficient, insufficient and weak evidence; unknown words; withheld draft; disagreeing sources; stale, superseded and deleted sources; streamed abstention; abstention switched off | ✅ |

31 new tests, 373 in total. **Running groups side by side:** each group needs its own database,
`KNOWRIX_TEST_DATABASE_SUFFIX=_a` uses `knowrix_test_a` (the name always starts with
`knowrix_test`, so no other database can be dropped).

## Backend Phase 14 results

Same environment as Phase 13; no new dependency (Ragas was considered and not added, TD-085).
Built, run and checked by Claude; no request reached a paid model.

| Run | Result |
|---|---|
| 2026-12-22, chat and abstention tests after moving the answering steps to `AnswerEngine` | **51 passed** (unchanged behaviour) |
| 2026-12-22, new unit tests, first run | **21 passed** |
| 2026-12-22, new integration tests, first run | 1 failed: a keyword-only run was marked `simulated` because of the stand-in embedder it does not use. Fixed in the code |
| 2026-12-22, second run | 2 failed: the spending limit let four questions start at once (fixed: the first question now runs alone to learn the cost), and the judge-failure test was stopped by abstention before judging (rewritten with a failing judge) |
| 2026-12-22, full suite, first run | 1 error: two test files named `test_evaluation.py` (renamed the unit file `test_evaluation_framework.py`) |
| 2026-12-22, full suite | **405 passed, 0 failed, 0 skipped** (136 against PostgreSQL); Ruff and format clean |
| 2026-12-22, migration `0049f1c5171d` | upgrade, downgrade, upgrade on a temporary database; `alembic check` clean |
| 2026-12-22, EXP-K-1 through the live API | 6 runs, 600 stored results, the same figures as Experiments B, C and J; no question words, warnings or errors in the server log |

### New tests

| File | Checks | Result |
|---|---|---|
| test_evaluation_framework.py (21) | per-question `answerable`, merged sets and their hash, same file name in two folders, request rules, context precision and recall, citation matching, metrics left out where they do not apply, the summary, bootstrap verdicts (improved, regressed, noise, too few), changed settings, judge scores, the judge's message, the stand-in judge, the Claude judge with a stub SDK (structured output, refusals, cut-off JSON, API errors), run settings, `simulated`, the code version from a Git folder | ✅ |
| integration/test_evaluation.py (11) | dataset versions and duplicates, administrators only, a retrieval run and its results, an answer run with the judge, comparisons and their refusal for different questions, evidence that does not match, a question subset, one run at a time, interrupted runs, the spending limit, a model without credentials, a judge failure, the management command | ✅ |

32 new tests, 405 in total.

## Backend Phase 15 results

New dependencies: Celery 5.7.0 and redis 8.2.1 (with kombu, billiard, amqp, vine and click
helpers), all pure Python, so Smart App Control is not involved. Redis 7 runs in Docker. Built,
run and checked by Claude.

| Run | Result |
|---|---|
| 2026-12-22, existing tests against the two-job processing | **2 failed**: they expected one job per version and changed the settings of a runner that is now built at startup. The tests were updated; behaviour unchanged |
| 2026-12-22, new integration tests, first run | 2 failed: Celery deprecates a task's `queue` attribute (warnings fail the suite; routes moved to `task_routes`), and the test worker read only the default queue (it now reads all three) |
| 2026-12-22, full suite, first run | 1 error (two files named `test_jobs.py`; the unit file is `test_job_queue.py`) and 1 failure (a test assumed it had the only dead letter in the shared test database) |
| 2026-12-22, full suite | **424 passed, 0 failed, 0 skipped** (145 against PostgreSQL); Ruff and format clean |
| 2026-12-22, clean-up added, full suite | **425 passed, 0 failed, 0 skipped** (146 against PostgreSQL); live run deleted 7 expired tokens and kept the one file in use |
| 2026-12-22, migration `da1f4036589e` | upgrade, downgrade, upgrade on a temporary database; `alembic check` clean |
| 2026-12-22, live check: real worker, Redis and API | see below |

**Live check (2026-12-22):** readiness `ready` with `database` and `queue`; `GET /jobs/workers`
listed the worker on three queues. An upload was `ready` 4.5 s later (most of it loading the
embedding model). A worker killed while embedding a 617 KB document: the job stayed `running`
until the 30 s lease passed, the new worker's sweep sent it again and took it over (try 2),
`ready` 82 s after the kill. Redis stopped: readiness `not_ready` (`queue: TimeoutError`), an
upload still answered 201 (8.8 s, shortened to 2.8 s afterwards) with its job `queued`;
Redis started: the sweep sent the job, `ready` 12 s later. An evaluation run went through the
`evaluation` queue. The Redis password appears in no log; no document text in any log.

### New tests

| File | Checks | Result |
|---|---|---|
| test_job_queue.py (10) | retry waits, leases and early starts, settings checks, the Redis address, Celery settings, the Celery dispatcher (queues, countdown, a failed send), the inline dispatcher, heartbeats (and a failing one) | ✅ |
| integration/test_jobs.py (10) | two jobs per version and a repeated delivery, retries with growing waits, dead letter and administrator retry, an unreadable file failing at once, takeover of an abandoned job, a running job left alone, a job abandoned on its last try, the sweep (lost and abandoned jobs, dead and live evaluation runs), administrator access, the clean-up (old tokens and unused app files only), **a real Celery worker** (in-memory broker) processing an upload | ✅ |

20 new tests, 425 in total.

## Backend Phase 16 results

No new dependency (redis-py came with Phase 15). Built, run and checked by Claude.

| Run | Result |
|---|---|
| 2026-12-22, existing tests with caching and limits (switched off in test settings) | **425 passed** |
| 2026-12-22, new cache and rate-limit tests, first run | **16 passed** |
| 2026-12-22, after writing cache entries in the background | 1 failed: a unit test read an answer back before the background write ran; it now lets the write run first |
| 2026-12-22, full suite | 1 error: two files named `test_cache.py`, the third such clash. Pytest now uses `--import-mode=importlib`, so test files may share names |
| 2026-12-22, limits added, full suite | 1 failed: an administrator search test expected two documents in its top 20, and documents left by other test files in the shared database crowded them out once the files were regrouped. It now names the documents it looks for; the new tests use their own words and clean up |
| 2026-12-22, full suite | **443 passed, 0 failed, 0 skipped** (155 against PostgreSQL); Ruff and format clean; `alembic check` clean (no migration this phase) |
| 2026-12-22, EXP-L-1 load test, before and after | 0 errors in every measured run |

### New tests

| File | Checks | Result |
|---|---|---|
| test_cache.py (9) | memory cache expiry and eviction, an unreachable Redis (miss, then the breaker), question vectors by model version, retrieval results round trip, only complete answers cached and replayed free, rate-limit rules, limits per subject and group, limits let through without Redis, password hashing in a thread | ✅ |
| integration/test_cache.py (7) | repeated searches cached (all four kinds) with identical results, other settings miss, upload and delete make results stale, users never share results, answers replayed at no cost (JSON and streaming), answer cache switched off, rate limits (429, `Retry-After`, unlimited groups), the statistics endpoint | ✅ |
| integration/test_limits.py (2) | the storage quota (every version, per user, freed by deleting), the daily spending limit (429 until midnight, per user) | ✅ |

18 new tests, 443 in total.

## Backend Phase 17 results

New dependencies: the OpenTelemetry SDK 1.46.2 with the OTLP/HTTP and Prometheus exporters and
the FastAPI, SQLAlchemy and Celery instrumentations 0.67b2 (with prometheus-client 0.27.0 and
wrapt 2.5.2). Their compiled parts (wrapt, protobuf's upb) loaded under Smart App Control.
Docker images: Jaeger 2.23.0, Prometheus 3.17.0, Grafana 13.4.1.

| Run | Result |
|---|---|
| 2026-12-22, full suite with instrumentation | every file failed to import: FastAPI's telemetry module triggers a deprecation warning in OpenTelemetry 1.46 and warnings are errors. That one warning is now ignored by its text (KI-083) |
| 2026-12-22, full suite | **443 passed** (instrumentation changed no behaviour) |
| 2026-12-22, new tests, first run | 3 failed: the model span was not ended when a caller stopped reading at the result (a real bug: it would have ended only at garbage collection; fixed), the Prometheus exporter adds scope labels (assertion fixed), and a test passed a plain string as a secret setting |
| 2026-12-22, second run | the HTTP metric still had the older name (`http.server.duration`); the stable conventions are now switched on |
| 2026-12-22, full suite | **452 passed, 0 failed, 0 skipped** (160 against PostgreSQL); Ruff and format clean; no migration |
| 2026-12-22, live check | see below |

**Live check (2026-12-22, API and worker exporting, stack running):** an upload's trace held 103
spans from both `knowrix-api` and `knowrix-worker` (the jobs continued the upload's trace); a
chat trace held every step and a GenAI model span with tokens and finish reason; no question,
document or answer text in any trace. Prometheus received all 17 metric families and loaded the
8 alert rules (all healthy). Grafana: the Prometheus data source healthy, the dashboard
provisioned (27 panels), every panel query returned data except cost (stand-in model), refusals
(before they were triggered) and server errors (none happened); 401 without the password. Ten
failed logins, then 429: Prometheus counted the refusals. Jaeger's older query API is gone, so
Grafana's Jaeger data source was removed (KI-079).

### New tests

| File | Checks | Result |
|---|---|---|
| test_telemetry.py (4) | a step is a span and a failure marks it; a model call is a GenAI client span (and a failed one is marked); log lines carry trace and span IDs; gauges report their latest values | ✅ |
| integration/test_observability.py (5) | a chat request is one trace with a span per step and GenAI attributes, the request ID on the server span, `X-Trace-ID`, no private text in any attribute; processing jobs in the upload's trace; errors with trace IDs and counted; the metrics endpoint shows steps, tokens, answers, jobs and health without private text; the optional metrics token | ✅ |

9 new tests, 452 in total.

## Backend Phase 18 results

No new dependency. The security and reliability audit and its report:
[SECURITY_RELIABILITY_REPORT.md](SECURITY_RELIABILITY_REPORT.md).

| Run | Result |
|---|---|
| 2026-12-23, audit tests, first run | 6 failed: the route list was empty (this FastAPI version includes routers lazily; the routes now come from the OpenAPI schema), the injection test counted the second user's own documents, the test DOCX bomb was too small to reach the limit, and 500 responses lacked the new headers (fixed in the error handler) |
| 2026-12-23, audit tests | **9 passed** |
| 2026-12-23, reliability tests, first run | 1 failed after 151 s: with the database unreachable, a login waited **132 s** for a 503 (finding F1; connect and statement timeouts added) |
| 2026-12-23, reliability tests | **8 passed** |
| 2026-12-23, `pip-audit` on 345 locked packages | 1 finding: Pillow 13.0.0, CVE-2026-137940, not reachable (KI-084) |
| 2026-12-23, full suite | **473 passed, 0 failed, 0 skipped** (177 against PostgreSQL); Ruff (security rules included) and format clean; no migration |
| 2026-12-23, live: PostgreSQL restarted under requests | 47 of 47 succeeded, slowest 0.57 s |
| 2026-12-23, live: PostgreSQL stopped for 8 s under requests | 503 `service_unavailable` after about 7 s (connect timeout plus readiness), then 200 again without restarting the API; no internals in responses |

### New tests

| File | Checks | Result |
|---|---|---|
| integration/test_security_audit.py (9) | 10 kinds of bad token on all 31 protected route and method pairs; a disabled account; 12 administrator route pairs; another user's document on 9 document route pairs; 8 SQL injection payloads; malformed bodies and raw input on every route; malicious uploads and a decompression bomb; rate-limit bypass attempts; security headers and 500 IDs | ✅ |
| integration/test_reliability.py (8) | an unreachable database; an unreachable Redis; a model that times out (JSON and streaming); a model that hangs (JSON and streaming); four concurrent processing requests; a crash halfway through saving | ✅ |
| test_hardening.py (4) | streaming deadline passes and cuts off; JSON-only job messages; database timeouts passed to the engine | ✅ |

21 new tests, 473 in total.

## Backend Phase 19 results

New development dependency: pytest-cov 7.1.0 (coverage 7.18.0; its compiled tracer loads under
Smart App Control).

| Run | Result |
|---|---|
| 2026-12-23, coverage of the full suite | **91%** of 7,345 statements (unit tests alone: 74%); CI requires 88% |
| 2026-12-23, evaluation gate, baseline and check (local) | the same figures as EXP-K-1; a check against the baseline passes in 106 s |
| 2026-12-23, evaluation gate with reranking switched off | **fails** as it should: recall@3 0.681 → 0.598 (−0.083, interval −0.169 to −0.000) |
| 2026-12-23, full suite (local) | **476 passed, 0 failed, 0 skipped**; Ruff and format clean |
| 2026-12-23, CI on pull request #1 (commit c8a10f5) | **all 7 jobs passed** in about 2 minutes; coverage 91%; evaluation gate passed with the baseline's figures |

### New tests

| File | Checks | Result |
|---|---|---|
| test_api_contract.py (2) | the OpenAPI schema equals the committed snapshot (breaking changes named); every route documents responses, lives under `/api/v1` and needs a login unless public | ✅ |
| integration/test_end_to_end.py (1) | register, log in, upload Markdown and PDF, both jobs, list, content, chunks, four searches, an answer with a citation, a streamed follow-up, the conversation, a new version found, a deletion, token rotation, reuse refused, logout | ✅ |

3 new tests, 476 in total.

## Backend Phase 20 results

| Run | Result |
|---|---|
| 2026-12-23, full suite (local) | **509 passed, 0 failed, 0 skipped** (321 unit, 188 integration); Ruff and format clean |
| 2026-12-23, production image build | 2 min the first time; 941 MB; every model file matches its pinned SHA-256 |
| 2026-12-23, production stack (Docker Desktop) | all services healthy in 24 s (cached image); smoke test **13 of 13** checks passed |
| 2026-12-23, restore drill | a document deleted after the backup came back and was searchable, a later account was gone, the app role kept row rights only; 16 to 20 s |
| 2026-12-23, rollback drill | v1 → v2 → v1; rollback in 14 s, `/health` showed the old commit |
| 2026-12-23, migration downgrade in the image | `da1f4036589e` down and up again |
| 2026-12-23, client-address probe | before: one shared login limit (F-20-1); after: one per client behind the proxy, forged headers from elsewhere ignored |
| 2026-12-23, Docker Scout | 0 fixable critical or high; 2 critical and 1 high in Debian's `perl`, unfixed upstream (KI-088) |
| 2026-12-23, memory at rest | API 428 MB, worker 434 MB, PostgreSQL 56 MB, Redis 5 MB |
| 2026-12-23, CI on pull request #3 (commit 44cc6b1) | **all 8 jobs passed**, including the new production image and smoke test job and the evaluation gate; coverage 91% |

### New tests

| File | Checks | Result |
|---|---|---|
| test_production_settings.py (20) | safe production settings accepted; each of 14 unsafe settings stops startup and is named; metrics allowed with a token; the same settings fine outside production; no secret in the error; HSTS only in production; the TLS mode in the database address | ✅ |
| test_prefetch.py (3) | matching model files pass; a changed file, an unpinned file or a missing file fails | ✅ |
| integration/test_app_role.py (9) | the app role reads and changes rows; creating, altering, dropping or truncating tables, changing the migration history and creating roles are refused; tables from later migrations are granted; short passwords refused | ✅ |
| integration/test_reliability.py (+1) | a document whose parsing outlasts the time limit fails with `time_limit` in time | ✅ |
| test_health.py (changed) | liveness reports `commit` | ✅ |

CI gains a job that builds the production image, starts the stack, runs the smoke test and takes
a backup on every change ("Production image and smoke test").

## Frontend Phase 1 results

| Run | Result |
|---|---|
| 2026-12-23, frontend tests (`npm test`) | **15 passed** (7 API client, 8 pages) in about 6 s |
| 2026-12-23, ESLint, types, API types check, production build | clean; 365 kB of script (114 kB compressed), 15 kB of CSS |
| 2026-12-23, `npm audit` | 0 vulnerabilities |
| 2026-12-23, backend full suite after the cookie sessions | **513 passed** (321 unit, 192 integration) |
| 2026-12-23, in the browser against the real API | register (short password refused before sending), signed in, upload processed to "Ready", reload kept the session, no token readable by page scripts, sign-out ended the session; desktop and phone widths checked |

### New tests

| File | Checks | Result |
|---|---|---|
| frontend `src/api/client.test.ts` (7) | token from memory; one refresh and retry after a 401; one refresh shared by simultaneous requests; ended session reported; the API error format parsed (code, message, request ID, details); no refresh for sign-in; non-API server errors explained | ✅ |
| frontend `src/routes/pages.test.tsx` (8) | signed-out visitors sent to sign-in with the example answer; cookie sign-in opens documents; API error message and request ID shown; short password refused before sending; empty documents invite an upload; statuses in words; upload; sign-out | ✅ |
| backend `integration/test_auth.py` (+4) | cookie session: no token in the body, cookie attributes, rotation, replay refused, logout clears; refresh without any token refused; body sessions unchanged; `Secure` in production | ✅ |

## Frontend Phase 2 results

| Run | Result |
|---|---|
| 2026-12-23, frontend tests | **25 passed** (10 new) |
| 2026-12-23, ESLint, types, build | clean; 119 kB compressed script |
| 2026-12-23, in the browser against the real API | a 16 KB Markdown document uploaded with progress, followed from "Reading…" to "Ready", its text (headings, serif passages) and 16 search pieces shown, deleted through the confirmation dialog, back on the list with "Deleted" |

Found and fixed in the browser check: long unbroken strings in document text (paths, setting
names) widened the page beyond the window, and opening the dialog then scrolled it sideways
(passages now wrap long words); search pieces kept the source file's line breaks inside
sentences (now shown as paragraphs); 2 KB was written "2.0 KB" (found by a test).

### New tests (`src/routes/documents.test.tsx`)

| Checks | Result |
|---|---|
| several files uploaded one after another with progress; an unsupported file refused at once; a file over 25 MB refused before sending; the API's reason shown for a refused upload; an upload with an expired token refreshes once and retries | ✅ |
| the document page opens from the list; text with headings, serif passages and page markers; tabs with arrow keys; search pieces and versions; processing followed step by step until the text appears; a failure explained and read again; a new version uploaded; deletion asks first, can be cancelled, returns to the list; a missing document explained | ✅ |

## Frontend Phase 3 results

| Run | Result |
|---|---|
| 2026-12-23, frontend tests | **35 passed** (10 new) |
| 2026-12-23, ESLint, types, build | clean |
| 2026-12-23, in the browser against the real API (stand-in model) | a question streamed into a new conversation (the address followed), the answer with citation 1 and its passage highlighted in the margin; two unanswerable questions drawn as "Not found in your documents"; a reload rebuilt the conversation from history; pointing at the citation lit up its passage |

Found and fixed in the browser check: the question appeared twice (as the page title and in the
thread; the title is now for screen readers only), and a new answer could stay hidden behind the
pinned question box (the page now follows the newest answer, with room for the box).

### New tests (`src/routes/ask.test.tsx`)

| Checks | Result |
|---|---|
| an event block parsed; an answer streamed, then shown with its passage highlighted in the margin and a citation link, the address moving to the new conversation, `Accept: text/event-stream` sent; pointing at a citation lights up its passage; "not found" drawn as an absence with the reason and the unmatched words, no error; an answer that cannot be written shows the API message; a document-scoped question sends the filter; with no documents the page points to uploading and the box is disabled; empty questions are not sent; answers split at citations from segments (unsupported parts marked) and from stored positions | ✅ |

## Frontend Phase 4 results

| Run | Result |
|---|---|
| 2026-12-23, frontend tests | **44 passed** (9 new) |
| 2026-12-23, ESLint, types, build | clean; 129 kB compressed script |
| 2026-12-23, in the browser against the real API | Search with two documents: one method (where each other method placed each passage; a repeated search from the cache) and all four side by side (pointing at a passage outlined it in every column); the public home page at desktop and phone widths; sign-in to the signed-in home page; a question asked there answered once on the Ask page |

Found and fixed in the browser check:
- A question handed from the home page to Ask was cancelled: React's development mode mounts
  each page twice on purpose, and the "stop the answer when leaving" cleanup ran in between. It
  now waits a moment to tell that apart from really leaving.
- A cited passage showed the quote highlighted and then the whole passage again, because the
  quote and the passage differed in line breaks. Quotes are now found with whitespace matched
  loosely.
- The public home page repeated its first paragraph under the example answer.

### New tests

| File | Checks | Result |
|---|---|---|
| `search.test.tsx` (5) | best match by default, where each method placed a passage, the address keeps the search, searched words highlighted; the chosen method and filters sent; four methods side by side with the same passage outlined everywhere; a refused search explained; highlighting skips short and common words | ✅ |
| `home.test.tsx` (5) | the public page (headline, sign-up and sign-in, the example, the three steps, "not found", the privacy facts); sign-in (with a cookie session) to the signed-in home page with recent conversations and document status; a question handed to Ask and asked once; a new member pointed to uploading; quotes found across different whitespace | ✅ |

## Frontend Phase 5 results

| Run | Result |
|---|---|
| 2026-12-23, frontend tests | **51 passed** (7 new) |
| 2026-12-23, ESLint, types, build | clean; 135 kB compressed script |
| 2026-12-23, in the browser against the real API, as an administrator | the six EXP-K-1 runs listed with their headline results; hybrid against reranked compared, matching the Phase 14 finding (evidence in the top 3 +0.098, interval +0.012 to +0.188, "Better"; the rest "No clear change"); a run's results and its 100 questions; the operations page |

Found and fixed in the browser check: the operations page printed "[object Object]" for job
counts and showed no cache figures (both are nested one level deeper than first assumed).

### New tests (`src/routes/admin.test.tsx`)

| Checks | Result |
|---|---|
| ordinary users get an explanation and no admin links; runs listed with headline results, two compared with the older as baseline; a comparison with verdicts in words, intervals and changed settings; a run's results, abstention decisions and questions; starting a run with the chosen settings; adding a question set from JSON and refusing a broken file; workers, job counts, cache figures and retrying a dead-lettered job | ✅ |

## Frontend Phase 6 results

| Run | Result |
|---|---|
| 2026-12-23, frontend unit tests | **52 passed** (1 new) |
| 2026-12-23, backend full suite | **514 passed** (1 new) |
| 2026-12-23, production stack with the web server | every service healthy; smoke test **16 of 16** (3 new web checks) |
| 2026-12-23, browser tests against the production stack (Playwright, Chromium) | **3 passed**, then 5 of 5 consecutive runs passed after the fixes below |
| 2026-12-23, accessibility scan (axe, WCAG 2.1 A and AA) on 8 pages | **no serious or critical problems** (public home, registration, documents empty and with a document, document page, search, Ask, signed-in home) |
| 2026-12-23, client-address probe through nginx | one limit per client behind the proxy; forged headers from elsewhere ignored |

Found and fixed by the browser tests:
- **The first answer of a new conversation could vanish.** `/ask` and `/ask/<id>` were two routes,
  so moving to the new conversation's address rebuilt the page and lost the answer in progress
  (hidden when the saved answer came back from history; visible when the answer failed). One
  route with an optional part now keeps the page.
- **The same answer could be cleared** when an error arrived in the same render as the new
  address: an answer now remembers its conversation and is dropped only when the address moves to
  a different one.
- **Page loads used up login attempts:** refreshing a session shared the login rate limit (10 a
  minute per address), so reloads and tabs could lock a person out. It has its own limit now.
- Signing out after a failed logout request no longer leaves an unhandled error.

### New tests

| File | Checks | Result |
|---|---|---|
| `frontend/e2e/journey.spec.ts` (3) | the whole journey through the production stack with an accessibility scan of each page; keyboard order and visible focus; security headers of the app and the API | ✅ |
| `src/routes/ask.test.tsx` (+1) | a failed first answer stays on screen when the address moves to the new conversation (events sent at once) | ✅ |
| backend `integration/test_cache.py` (+1) | refreshing a session has its own limit, apart from logins | ✅ |

### Colour contrast (WCAG 2.1: 4.5:1 for text)

| Pair | Ratio |
|---|---|
| Ink on paper / on sheet | 14.6:1 / 15.9:1 |
| Graphite (secondary text) on paper / on sheet | 5.3:1 / 5.8:1 |
| Proof (evidence states) on paper / on sheet | 5.8:1 / 6.4:1 |
| Red pencil (errors) on sheet / on paper | 6.5:1 / 6.0:1 |
| Ink on highlighter (quoted text) | 11.8:1 |
| Paper on ink (buttons) / white on red pencil (delete) | 14.6:1 / 6.5:1 |

## Fix: hand-typed headings in Word files (2026-12-23)

| Run | Result |
|---|---|
| Parser and chunker tests | **75 passed** (2 new: headings typed by hand recognised, sentences, list items and partly bold lines not; a trailing heading joins the section before) |
| Backend full suite | **516 passed** |
| The owner's résumé, re-read in the production stack (scores only, no text read out) | 0 → 9 sections, 2 → 5 pieces; scores in KNOWN_ISSUES KI-099 |

## Fix: résumé questions refused before the model (2026-12-23)

| Run | Result |
|---|---|
| Evidence and chunking tests | **12 new** (a question names a section by its title words, stop words never do; a named section turns insufficient evidence into weak; request words are not topic words; chunks record every section) |
| Backend full suite | **525 passed** |
| Evaluation gate (benchmark, local) | passed: abstention accuracy 0.910 → 0.920, retrieval and context unchanged |
| The owner's résumé (free version, answers by the stand-in) | education (3 phrasings) and projects answered; salary and favourite food not found |

## UI refresh (2026-12-28)

| Run | Result |
|---|---|
| Frontend unit tests | **55 passed** (3 new: answer formatting, topics from headings) |
| Type check and lint | clean |
| In the browser, against the production backend with the real model | home, topics, answering with progress steps, formatted answer with sources, "Not found" with topics; desktop 1440×900 and phone 375×812 |

## Gaps

- Not tested automatically in Phase 7: a real model download (tests never use the network),
  embedding speed on large documents (measured once in EXP-E-1, not in tests), two
  processing runs embedding at the same moment (the model is loaded once behind a lock and its
  ONNX Runtime session is shared, which ONNX Runtime allows; reviewed in code), and `hnsw.ef_search` settings (the parameter is passed through, not measured
  against results; Phase 8).
- Not tested automatically in Phase 4: two versions uploaded at the same moment (the row lock),
  a failed file removal after a delete (the warning path), removal of the saved file when the
  commit fails, and DOCX and HTML uploads through HTTP (both are checked at the
  `check_file` level; HTML only through the shared UTF-8 rule). Each was reviewed in code.
- Not tested automatically in Phase 5: two `/process` requests at the same moment (the row
  lock), the runner's "unexpected error" path (for example the database failing mid-run), a
  restart **while** a real parse is running (simulated by marking a job `running`), and
  startup recovery with the database down. Each was reviewed in code.
- Not tested automatically in Phase 6: chunking very large documents (timed once in
  PERFORMANCE_REPORT, not part of the suite), non-English text with the token counter, and
  a chunking setting changed between two runs of the same document (the saved `chunking`
  description shows it; reviewed in code).
- Phase 5 tests use small synthetic documents. Real-world PDFs (multi-column layouts, scans,
  forms, unusual fonts), large Word files and real web pages are not part of the suite; the
  evaluation data set (Phase 14) should include some (KI-030).
- No coverage measurement yet (add `pytest-cov` in Phase 19 if needed).
- No CI: tests run locally only until Phase 19. CI will need a PostgreSQL service for the
  integration tests and the JWT secret (KI-019).
- Not tested automatically: an expired refresh token (needs a controllable clock), two
  requests using one refresh token at the same moment (the row lock), and the timing of
  unknown-email logins. Each was reviewed in code.
- Repositories exist for users, roles, refresh tokens, audit events, documents, versions,
  text blocks, processing jobs and chunks; tests for the other tables' repositories come with
  the phases that add them (7, 12, 14).
- Enum `CHECK`s, the vector-size `CHECK` and `SET NULL` rules were verified on a throwaway
  database but have no permanent automated test yet. Add them with the repositories that write
  those tables.
- `X-Request-ID` missing on 500 responses is a known gap, not covered by a test (KI-007).
