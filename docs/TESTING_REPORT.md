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

The 41 integration tests need PostgreSQL from `docker-compose.yml` (start Docker Desktop, then
`docker compose up -d` in `C:\dev\knowrix`). Without it they are **skipped**, not failed.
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

## Gaps

- Not tested automatically in Phase 4: two versions uploaded at the same moment (the row lock),
  a failed file removal after a delete (the warning path), removal of the saved file when the
  commit fails, and DOCX and HTML uploads through HTTP (both are checked at the
  `check_file` level; HTML only through the shared UTF-8 rule). Each was reviewed in code.
- No coverage measurement yet (add `pytest-cov` in Phase 19 if needed).
- No CI: tests run locally only until Phase 19. CI will need a PostgreSQL service for the
  integration tests and the JWT secret (KI-019).
- Not tested automatically: an expired refresh token (needs a controllable clock), two
  requests using one refresh token at the same moment (the row lock), and the timing of
  unknown-email logins. Each was reviewed in code.
- Repositories exist for users, roles, refresh tokens, audit events, documents and versions;
  tests for the other tables' repositories come with the phases that add them (5–7, 12, 14).
- Enum `CHECK`s, the vector-size `CHECK` and `SET NULL` rules were verified on a throwaway
  database but have no permanent automated test yet. Add them with the repositories that write
  those tables.
- `X-Request-ID` missing on 500 responses is a known gap, not covered by a test (KI-007).
