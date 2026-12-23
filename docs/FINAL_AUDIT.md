# Final Architecture and Security Review

- **Date:** 2026-12-23 (Backend Phase 20, carried out by Claude)
- **Code:** the commit of this review's pull request; 509 automated tests, all passing; 91%
  of the code run by the tests (Phase 19 measurement)
- **Scope:** the whole backend (37 API operations under `/api/v1`, the worker, 22 tables in 9
  migrations, about 15,900 lines of application code and 9,700 lines of tests) and its
  production deployment (`backend/Dockerfile`, `docker-compose.prod.yml`, `deploy/`).
- **Not in scope:** a hosting provider (none chosen; the stack was run on the development
  laptop's Docker Desktop), the frontend (not built), the real language model's behaviour (no
  API key yet, KI-057).
- **Builds on:** [SECURITY_RELIABILITY_REPORT.md](SECURITY_RELIABILITY_REPORT.md) (Phase 18:
  14 failure scenarios tested on every commit) and the CI gates of Phase 19.

## Method

1. **Architecture:** each module checked against the master instruction's ten mandatory rules
   and its layering (routes → services → repositories → database; AI and infrastructure
   behind interfaces).
2. **Security:** the API checked item by item against the OWASP API Security Top 10 (2023),
   plus the risks particular to retrieval and language models.
3. **Deployment:** the production image and stack built and run; every claim below about them
   was checked on the running containers (`docker inspect`, live requests, a backup and
   restore drill, a rollback drill).
4. **Scanners:** Ruff with the Bandit security rules on all code, `pip-audit` on every locked
   package (in CI on every change and weekly), Docker Scout on the image, a search of the image
   for secrets, the secret scan before every commit.

## Architecture review

| Rule (master instruction §7) | Finding | Verdict |
|---|---|---|
| 1. Modular architecture | `api/` (routes, schemas only) → `services/` (business logic) → `repositories/` (SQL) → `db/`; AI behind protocols (`embeddings/base.py`, `retrieval/rerank.py`, `generation/providers.py`); infrastructure in `core/`, `cache/`, `jobs/`. No route touches SQL; no repository calls a model. | ✅ |
| 2. Dependency management | uv with `uv.lock`; CI installs with `--locked`; 23 runtime and 4 development dependencies, each justified in TECHNICAL_DECISIONS; the image installs exactly the lock file. | ✅ |
| 3. Configuration | Pydantic Settings for everything (`KNOWRIX_*`), `.env.example` and `.env.production.example` with placeholders only; production refuses unsafe settings at startup (new in Phase 20). | ✅ |
| 4. Database integrity | SQLAlchemy 2.0 and Alembic; 9 migrations, each with a tested downgrade; a test checks the models and the migrations match; the app's role cannot change the schema (new in Phase 20). | ✅ |
| 5. Security | Authentication on every route but health and sign-in; ownership enforced in SQL; administrator routes behind a role made only by a server command. | ✅ |
| 6. Error handling | One error format (`error.code`, `message`, `request_id`, `details`) from central handlers; no stack trace reaches a client (tested on every route in Phase 18). | ✅ |
| 7. Testing | 509 tests: unit, integration, API, database, retrieval, authentication, security, regression (API contract, evaluation gate), end to end; CI blocks merging unless six checks pass. | ✅ |
| 8. Performance | Every optimisation measured first: chunk sizes (EXP-C), retrievers (EXP-B, G, H), caching and load (EXP-L-1); query plans checked. | ✅ |
| 9. Documentation | API, architecture, database schema, decisions (TD-001 to TD-092), known issues, experiments, phase reports, this review, the deployment guide. | ✅ |
| 10. Backward compatibility | Every change to the API fails the contract test until the committed snapshot is updated; breaking changes are named. Phase 20's only API change adds a field (`commit` on `/health`). | ✅ |

**Design strengths.** Jobs are the source of truth in PostgreSQL, not in Redis: losing Redis
loses no work, and the sweep re-sends what was queued. One image for every backend role keeps
what runs in CI identical to what runs in production. Every model sits behind a small interface
with a deterministic stand-in, so 509 tests run in about 90 seconds without downloads or cost.

**Design limits** (accepted for this size; KNOWN_ISSUES): one API container and one database
on one machine, no failover (KI-089); the worker's thread pool cannot kill a stuck parsing
thread, only stop waiting for it (KI-032); fixed-window rate limits (KI-075).

## Security review: OWASP API Security Top 10 (2023)

| Risk | Protection | Evidence | Verdict |
|---|---|---|---|
| API1 Broken object-level authorization | Every document, version, chunk, conversation and search filtered by owner in SQL; another user's object answers 404 | Phase 18: all 9 document route and method pairs with another user's id; searches with a foreign document filter find nothing | ✅ |
| API2 Broken authentication | Argon2id passwords; HS256 tokens with expiry, type and subject checked, user re-read each request; refresh tokens rotated, reuse revokes the family; login limited per client | 10 kinds of bad token on all 31 protected pairs (Phase 18); per-client login limit behind the proxy fixed and tested in Phase 20 (F-20-1) | ✅ |
| API3 Broken object-property-level authorization | Requests and responses are explicit Pydantic schemas: unknown fields are ignored, nothing like `role` or `owner_id` can be set by a client; responses never include password hashes or storage paths | Schema review; contract snapshot lists every field | ✅ |
| API4 Unrestricted resource consumption | 25 MB uploads checked while they arrive, page and expansion limits, storage quota, rate limits per group, daily spending limit, statement timeout, answer deadline, **job time limit (Phase 20)**, memory limits per container | Phase 16, 18 and 20 tests | ✅ |
| API5 Broken function-level authorization | `require_role("administrator")` on all evaluation, job and system routes; no route to make oneself administrator | All 12 administrator pairs refuse ordinary users (Phase 18) | ✅ |
| API6 Unrestricted access to sensitive business flows | Registration and login limited per client; answers limited per user and by daily spending | Rate-limit tests; registration still reveals whether an email exists (KI-020, accepted) | ⚠️ accepted |
| API7 Server-side request forgery | The API never fetches a URL given by a client; the only outbound calls go to the configured Anthropic endpoint | Code review | ✅ |
| API8 Security misconfiguration | Production refuses debug, stand-ins, wildcard CORS, missing secrets; docs hidden; security headers and HSTS; no server banner; non-root, read-only containers without capabilities; database and Redis on an internal network | Live checks on the production stack (Phase 20) | ✅ |
| API9 Improper inventory management | One versioned prefix (`/api/v1`); the OpenAPI snapshot is the inventory and changes only with review; no hidden or old endpoints | Contract test (Phase 19) | ✅ |
| API10 Unsafe consumption of APIs | Claude's responses parsed with the official SDK, timeouts and retries bounded, refusals and failures mapped to clean errors, citations checked against the sent passages before display | Phase 12, 13 and 18 tests (model timeouts and hangs) | ✅ |

**Retrieval and language-model risks** (OWASP Top 10 for LLM applications):

| Risk | Protection | Verdict |
|---|---|---|
| Prompt injection through documents | The system prompt treats document text as data; the model has no tools and cannot act; a user's documents reach only that user's answers; answers without a valid citation are withheld | ⚠️ designed, not yet tested against the real model (KI-057) |
| Sensitive information disclosure | Retrieval is filtered by owner before the model sees anything; caches are keyed by user; logs never contain questions, answers or document text | ✅ |
| Unbounded consumption | Per-user answer limits, a daily spending limit, a cost limit per evaluation run | ✅ |
| Supply chain | Locked dependencies audited on every change; model files checked against pinned SHA-256 checksums while the image is built (Phase 20) | ✅ |
| Misinformation | Evidence thresholds and abstention ("not found in your documents"), conflict notes, uncited claims withheld (Phase 13) | ✅ (thresholds from a small question set, KI-062) |

## Deployment review: findings in Phase 20

| ID | Finding | Severity | Fix | Evidence |
|---|---|---|---|---|
| F-20-1 | Through Docker's published port every client appeared as the network gateway (`172.20.0.1`): ten failed logins a minute from anyone would have blocked logins for everyone | High | A fixed network range; `X-Forwarded-For` trusted only from its gateway (the reverse proxy), ignored from anyone else | Live probe: before, one shared bucket and forged headers ignored; after, one bucket per client behind the proxy, forged headers from elsewhere still ignored |
| F-20-2 | The app connected as the database owner: an injection flaw could have altered or dropped tables | Medium | `knowrix_app` role with row rights only, created by `migrate` on every deployment; API and worker hold only its password | 9 tests (create, alter, drop, truncate, role creation refused; later tables granted); live `pg_stat_activity` shows the API and worker as `knowrix_app` |
| F-20-3 | A document job had no time limit (KI-032) | Medium | `KNOWRIX_JOB_TIME_LIMIT_SECONDS` (15 min): the job is stopped and fails with a clear message | Test with a parse that outlasts a 1 s limit |
| F-20-4 | Model files were downloaded without verification | Medium | SHA-256 of every model file pinned; the image build fails on any difference | 3 tests; the pinned hashes match the copies downloaded weeks earlier on the laptop |
| F-20-5 | Every backend container received every secret in the settings file, including the Grafana password and the database owner password | Low | Each container gets only the settings it uses | `docker compose config`: no infrastructure password in the API, worker or migration environments |
| F-20-6 | No HSTS (deferred from Phase 18) | Low | `Strict-Transport-Security` on every production response, including 500s | Test; live header |
| F-20-7 | Database connections could not require TLS for a hosted database | Low | `KNOWRIX_DATABASE_SSL_MODE` and root certificate, in the connection address (app, Alembic, tools) | Test |
| F-20-8 | The base image (`python:3.12-slim`, Debian 13) carries 2 critical and 1 high vulnerability in `perl`, without a fix yet | Low in this image | Accepted: the app never runs Perl and nothing executes user input in a shell; rebuild when Debian ships fixes (KI-088) | Docker Scout: 0 fixable critical or high; no other critical or high in any package |

Checked and in order: the image runs as user 10001 with the code read-only; containers have a
read-only filesystem, no Linux capabilities and no privilege escalation; PostgreSQL and Redis
publish no port and sit on a network without internet access; the API listens on 127.0.0.1
only; no `.env`, key or token exists in the image or its environment; secrets are generated by
`make_env.py`, never printed, and ignored by Git.

## Reliability review

| Concern | State |
|---|---|
| Data loss | Daily backup script with checked archives; a restore drill brought back a deleted document and removed a later account (16 to 20 s); jobs survive a Redis loss |
| Bad release | Each release keeps its image tag; rollback drill v2 → v1 in 14 s, confirmed by `commit` on `/health`; migrations additive with tested downgrades |
| Crashes | `restart: unless-stopped`; health checks on every service; the worker sweep takes over abandoned jobs; dead letters after 3 attempts |
| Dependencies down | Database or Redis down: clean 503, readiness reports which; connect timeout 5 s, statement timeout 60 s (Phase 18) |
| Overload | Rate limits, quotas, memory limits per container; load test EXP-L-1 (Phase 16) |
| Visibility | JSON logs with request and trace IDs, rotated; traces, metrics, dashboard and alerts with `--profile observability` |

## Residual risks

Accepted for a single-server deployment of this size, each recorded in KNOWN_ISSUES:

1. Answers, the judge and prompt-injection resistance have not been run with the real model
   (KI-057, KI-066). **Before real users: run the evaluation with the real model.**
2. One API container, one database, one machine: a few seconds of downtime per deployment, no
   failover (KI-089).
3. Registration reveals whether an email has an account (KI-020).
4. Uploaded files are type-checked but not scanned for malware (KI-023); they are never served
   back to anyone.
5. A stuck parsing thread keeps running after its job's time limit until it finishes (KI-032).
6. The base image's `perl` vulnerabilities until Debian fixes them (KI-088).
7. Rate limits use fixed windows and are let through when Redis is down (KI-075).

## Verdict

The backend meets the master instruction's ten rules, the OWASP API Top 10 checks pass except
one accepted item, and the production stack was built, run, smoke-tested, backed up, restored
and rolled back successfully. It is ready to deploy on a single server behind a TLS proxy.
Before real users rely on its answers, the evaluation must be run with the real model
(residual risk 1).
