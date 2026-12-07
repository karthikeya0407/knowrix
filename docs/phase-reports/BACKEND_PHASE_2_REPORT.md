# Backend Phase 2 Completion Report: Database Architecture and Persistence

- **Dates:** 2026-12-05 to 2026-12-07
- **Status:** Complete, awaiting gate approval
- **Commits:** `1f0790d` (PostgreSQL in Docker, connection, fake database for tests),
  `02f730f` (13 models, Alembic, first migration), `47342dd` (sessions, repositories,
  database errors, integration tests), plus this documentation commit

## Objective

A fully migrated and tested PostgreSQL schema, with the connection, session and transaction
handling, repositories and error handling that later phases build on. No API endpoints.

## Delivered

| Deliverable (master instruction) | Evidence |
|---|---|
| PostgreSQL connection | `docker-compose.yml` (PostgreSQL 18.7 + pgvector 0.8.7, `127.0.0.1:5432`); `app/db/postgres.py` |
| Async database access | SQLAlchemy 2.0.59 async + psycopg 3.3.9 (TD-025) |
| Configuration | `KNOWRIX_DATABASE_*` settings, `SecretStr` password, both `.env.example` files (TD-026) |
| Connection pooling | `pool_size` 5, `max_overflow` 10, `pool_timeout` 30 s, `pool_pre_ping`; readiness reuses pooled connections (6–8 ms after the first) |
| SQLAlchemy models | 13 tables in `app/models/` ([DATABASE_SCHEMA.md](../DATABASE_SCHEMA.md)) |
| Entities | users, roles, documents, document versions, processing jobs, chunks, embeddings, conversations, messages, citations, evaluation datasets, evaluation runs, audit events |
| Primary keys, foreign keys, unique constraints, indexes | UUID v7 keys; 14 foreign keys, each indexed and with an explicit `ON DELETE`; 8 unique and 13 check constraints; 17 secondary indexes; all named by convention (counted in the live database) |
| Relationships, timestamps, ownership | `lazy="raise"`, `passive_deletes="all"`; `created_at` everywhere, `updated_at` where rows change; `owner_id` on documents and conversations |
| Alembic migrations | `alembic/`, revision `5d4173b6cd21`; `alembic check` reports no drift |
| Session management and transactions | `app/db/session.py`: one session per request, rollback on failure (TD-031) |
| Repositories | `app/repositories/base.py`, `users.py` |
| Database error handling | 409 for rule violations, 503 for outages, no leaked details (TD-032) |
| Tested schema | 8 integration tests on a separate migrated database (TD-033) |

## Verification (2026-12-07)

| Check | Result |
|---|---|
| `uv run python -m pytest -q` | ✅ 26 passed, 0 warnings, 2.16 s (after one blocked run, see below) |
| `uv run python -m pytest -m "not integration"` | ✅ 18 passed, 8 deselected |
| `uv run ruff check .` / `ruff format --check .` | ✅ All checks passed / 37 files formatted |
| `uv run python -m alembic current` | ✅ `5d4173b6cd21 (head)` |
| `uv run python -m alembic check` | ✅ No new upgrade operations detected |
| Integration tests without PostgreSQL | ✅ Skipped, not failed (2026-12-06) |
| Development data untouched by tests | ✅ After a run only `knowrix` remains, with 0 roles (2026-12-06) |
| Live readiness against PostgreSQL; outage → 503; automatic recovery | ✅ (2026-12-05) |
| Server without `--reload` on the selector loop | ✅ readiness 200 (2026-12-06) |
| `main` in sync with `origin/main` before the docs commit | ✅ `47342dd` pushed |

**One failed run, reported honestly:** the first test run on 2026-12-07 could not import
psycopg, because Smart App Control blocked its bundled `libcrypto` DLL once (Code Integrity
event 3077). The run immediately after passed, as did 8 further imports. Recorded as KNOWN_ISSUES
KI-013.

Full results: [TESTING_REPORT.md](../TESTING_REPORT.md).

## Security review

Details in [SECURITY.md](../SECURITY.md).

- The database password exists only in the two ignored `.env` files. `alembic.ini` and the
  `.env.example` files contain no secret; staged changes were scanned before every commit.
- PostgreSQL listens on `127.0.0.1` only.
- Queries use bound parameters (no SQL injection); query values are hidden from errors and logs
  (`hide_parameters`).
- Clients never see SQL, constraint names or connection details: 409 and 503 use fixed messages.
- PostgreSQL itself enforces lowercase unique emails, valid statuses, vector sizes and delete
  rules, so a bug in Python code cannot bypass them.
- UUID v7 IDs cannot be guessed by counting.
- **Not yet protected:** no authentication until Phase 3; the app connects as the database
  owner (a least-privilege user is planned for Phase 20).

## Performance review

No benchmarks were run: the tables are empty and the indexes that matter for RAG (vector,
full-text) arrive in Phases 7 and 9. Single observations and the design choices are in
[PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md).

## Documentation

- **Rewritten:** DATABASE_SCHEMA (the real schema, delete behaviour, migration commands).
- **Updated:** TECHNICAL_DECISIONS (TD-024 to TD-033), KNOWN_ISSUES (KI-010 to KI-013; KI-001,
  KI-005, KI-006 updated), SECURITY, TESTING_REPORT, PERFORMANCE_REPORT, API_DOCUMENTATION,
  BACKEND_ARCHITECTURE, BACKEND_ROADMAP, CHANGELOG, PROJECT_STATUS, README.
- **New:** this report.

## Problems met and how they were solved

| Problem | Root cause | Fix |
|---|---|---|
| SQLAlchemy 2.1 and asyncpg would not import | Smart App Control blocks their compiled modules | SQLAlchemy `<2.1` (pure-Python fallback) and psycopg 3 (TD-025) |
| Async psycopg failed on Windows | Default `ProactorEventLoop` is unsupported | Selector loop in Alembic, tests and the server (TD-029) |
| A test hit the real database | The test app created `PostgresDatabase` | `FakeDatabase` injected through `create_app(database=...)` |
| Login failed after choosing a personal password | The two `.env` files differed only in letter case; PowerShell's `-eq` ignores case | Compared case-sensitively (`-ceq`) and copied the exact value |
| Personal password typed into a committed `.env.example` | Wrong file edited | Restored `change-me` before committing; the password lives only in `.env` |
| `alembic.exe` blocked | Unsigned launcher | `uv run python -m alembic` |
| `alembic revision` and `pytest` failed with "No 'script_location'" / "No module named 'app'" | Run from `C:\dev\knowrix` instead of `backend` | Run `uv` commands from `C:\dev\knowrix\backend` |
| Deleting a role in use gave a NOT NULL error, not 409 | The ORM cleared `users.role_id` before the database could refuse | `passive_deletes="all"` (TD-028); found by a test before any user saw it |
| Ruff sorted `alembic` imports inconsistently | `backend/alembic` folder has the library's name | `known-third-party = ["alembic"]` |
| psycopg failed to load once | Smart App Control blocked its `libcrypto` DLL once | Rerun; documented as KI-013 |

## Incomplete or deferred work

| Item | Status |
|---|---|
| Repositories for documents, chunks, embeddings, chat, evaluation, audit | With the phases that use them (3, 4, 6, 7, 12, 14) |
| Permanent tests for enum checks, vector-size check and `SET NULL` rules | Verified once on a throwaway database; tests added with those repositories |
| Vector index and fixed vector size | Phase 7 |
| Full-text search column and index | Phase 9 |
| Least-privilege database user, backups, TLS | Phase 20 |
| SQLAlchemy 2.1 / asyncpg in Linux containers | Phase 20 (KI-010) |
| Intermittent Smart App Control block of `libcrypto` | Watching (KI-013) |
| Free space on C: (23.7 GB) | Before Phase 7 (KI-001) |
| Delete old `C:\dev\rag-platform` folder | Open (KI-006) |

## Lessons learned

- Try every design on a throwaway database first: the models, the Alembic setup and the
  repositories were all proven there before they reached the project.
- Let the database enforce the rules. Tests then check the database, not just the Python code.
- Integration tests find bugs that unit tests with fakes cannot (the role-delete bug).
- Compare secrets case-sensitively, and check them by length and success, never by printing.
- Always read autogenerated migrations: Alembic did not know the `vector` extension was needed.
- Check the folder before every command: most failures this phase were "right command, wrong
  folder".

## Gate

Phase 3 (Authentication and Authorization) starts only after the approval:
**"PHASE COMPLETED — START NEXT PHASE"**.
