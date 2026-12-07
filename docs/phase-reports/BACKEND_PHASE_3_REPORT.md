# Backend Phase 3 Completion Report: Authentication and Authorization

- **Date:** 2026-12-07 (started and finished the same day, after the Phase 2 approval)
- **Status:** Complete; gate approved on 2026-12-07
- **Commits:** `a9956a1` (authentication: 23 files), plus this documentation commit

## Objective

Users can register, log in, stay logged in safely and log out; endpoints can require a
logged-in user or a specific role; security-relevant events are recorded. No document or RAG
features.

## Delivered

| Deliverable | Evidence |
|---|---|
| Password hashing | Argon2id via argon2-cffi 25.1.0 (TD-034); `app/core/security.py` |
| Access tokens | JWT HS256, 15 minutes, algorithm pinned, claims required (TD-035) |
| Refresh tokens | Random, stored as SHA-256 hashes, rotated on every use, session revoked on reuse (TD-036) |
| Token storage | `refresh_tokens` table, migration `839f67df9b62` |
| Roles | `user` (default) and `administrator`, seeded by the same migration (TD-039) |
| Endpoints | `POST /api/v1/auth/register`, `/login`, `/refresh`, `/logout`; `GET /api/v1/auth/me` ([API_DOCUMENTATION.md](../API_DOCUMENTATION.md)) |
| Authorization | `CurrentUser` and `require_role(...)` in `app/api/dependencies.py`; 401 vs 403 |
| Service layer | `app/services/auth.py`, the first service (TD-038) |
| Repositories | `RefreshTokenRepository`, `AuditEventRepository`, `UserRepository.get_with_role` |
| Audit log | `auth.registered`, `auth.login_succeeded`, `auth.login_failed` (with reason), `auth.refresh_token_reused`, `auth.logout` |
| Configuration | `KNOWRIX_JWT_SECRET_KEY` (required at startup, TD-037), token lifetimes; `.env.example` |
| Tests | 28 new: 12 unit, 16 integration (54 in total) |

## New dependencies

| Package | Version | Why | Smart App Control |
|---|---|---|---|
| argon2-cffi | 25.1.0 | Argon2id password hashing (TD-034) | Compiled bindings import fine (tested in a throwaway environment first) |
| pyjwt | 2.15.1 | Signing and checking access tokens (TD-035) | Pure Python |
| email-validator | 2.4.0 | Needed by Pydantic's `EmailStr` | Pure Python |

They also brought in argon2-cffi-bindings 26.2.0, cffi 2.1.1, pycparser 3.12 and dnspython
2.9.2.

## Verification (2026-12-07)

| Check | Result |
|---|---|
| `uv run python -m pytest -q` | ✅ 54 passed, 0 warnings, 5.46 s |
| `uv run python -m pytest -m "not integration"` | ✅ 30 passed, 24 deselected |
| `uv run ruff check .` / `ruff format --check .` | ✅ All checks passed / 49 files formatted |
| `uv run python -m alembic current` / `check` | ✅ `839f67df9b62 (head)` / no new upgrade operations |
| Roles in the development database | ✅ `administrator`, `user` |
| Startup without the JWT secret | ✅ refused with a message naming the variable |
| Manual `/docs` test with a made-up account | ✅ register and login worked; 1 user, 2 audit events and 1 hashed refresh token in the database. `/me` was not confirmed separately (covered by a test) |
| Every user-written file compared by hash with the tested draft | ✅ identical |
| Staged diff scanned for secrets before the commit | ✅ no `.env`, neither real secret |
| Commit uses the GitHub noreply email; `main` pushed | ✅ `28c4b95..a9956a1` |

Full results: [TESTING_REPORT.md](../TESTING_REPORT.md).

**One expected failure, reported honestly:** right after migration `839f67df9b62`, 6 of the
26 existing tests failed with a duplicate role name. The Phase 2 database tests created a role
called `user` themselves, which the migration now creates. The tests were changed to use the
seeded role; no application code changed.

## Security review

Details in [SECURITY.md](../SECURITY.md).

- Passwords: Argon2id with salt; 12–128 characters; never returned, logged or echoed.
- Login failures look identical (unknown email, wrong password, disabled account), including
  in timing; the true reason is only in the audit log.
- Tokens: only HS256 accepted (`alg: none` rejected, tested); a 64-character secret that exists
  only in `backend/.env`; refresh tokens stored as hashes and revoked as a whole session when
  an old one is reused (tested).
- Every authenticated request re-reads the user and role, so disabling an account works
  immediately (tested).
- **Not yet protected:** no rate limiting on login and registration (KI-015); access tokens
  live up to 15 minutes after logout (KI-017); registration reveals that an email is taken
  (KI-020). The API must still run only on a developer machine.

## Performance review

No load benchmarks were run. Measured once: an Argon2id hash or check takes about 80 ms on
this laptop (7 runs, median 80.8 / 80.9 ms). This cost is deliberate, but it currently blocks
the event loop during register and login (KI-014, to fix in Phase 16). Details:
[PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md).

## Documentation

- **Updated:** TECHNICAL_DECISIONS (TD-034 to TD-040; the token-storage and hashing decisions
  are no longer pending), KNOWN_ISSUES (KI-014 to KI-020), SECURITY, API_DOCUMENTATION (auth
  endpoints and flow), DATABASE_SCHEMA (`refresh_tokens`, seeded roles, migration history),
  TESTING_REPORT, PERFORMANCE_REPORT, BACKEND_ARCHITECTURE (version 3.0), BACKEND_ROADMAP
  (Phase 4 preview), CHANGELOG, PROJECT_STATUS, README (how to create the secret).
- **New:** this report.

## Problems met and how they were solved

| Problem | Root cause | Fix |
|---|---|---|
| Making the secret required would break Alembic | Alembic also builds `Settings()` and has no secret to give | Empty allowed in `Settings`, short refused, startup check in `create_app` (TD-037) |
| `IndentationError` in `main.py` after pasting | The pasted lines under `if` lost their indentation | Indented in VS Code; whole-file replacement used for later edits |
| Extra spaces at the end of a line or file after pasting | VS Code auto-indent | `ruff format`, or re-saving |
| 6 tests failed after migration #2 | Tests created the `user` role that the migration now seeds | Tests use the seeded role |
| A failed login would not be recorded | The request's rollback would also undo the audit event | Commit the audit event before raising the 401 (TD-038) |
| I told the user to add a blank line in `main.py` that the tested draft did not have | My mistake in the instructions | Corrected; the file matches the draft |
| I said the commit would have 24 files; it had 23 | My miscount | Corrected before the commit |

## Incomplete or deferred work

| Item | Status |
|---|---|
| Rate limiting on login and registration | Phase 16 (KI-015) |
| Password hashing off the event loop | Phase 16 (KI-014) |
| A way to create administrators | With the first admin feature (KI-016) |
| Clean-up of old refresh tokens | Phase 15 (KI-018) |
| CI with the database and JWT secret | Phase 19 (KI-019) |
| Refresh token in an `HttpOnly` cookie | With the frontend |
| Tests for an expired refresh token and for simultaneous use of one token | Reviewed in code; tests later (TESTING_REPORT gaps) |
| Free space on C: (23.7 GB) | Before Phase 7 (KI-001) |
| Delete old `C:\dev\rag-platform` folder | Open (KI-006) |

## Lessons learned

- Decide what the client may learn from an error before writing the code: login failures
  were designed to look identical, and a test proves it.
- Writes that must survive a failed request (audit records) need their own commit.
- Seeding data in a migration can break tests that create the same data; run the whole
  suite right after every migration.
- Replace whole files instead of pasting single lines: every paste problem this phase came
  from partial edits.
- Secrets can be created, used and checked without anyone seeing them: generate them in place
  and verify by length.

## Gate

Phase 4 (Document Management API) starts only after the approval:
**"PHASE COMPLETED — START NEXT PHASE"**.
