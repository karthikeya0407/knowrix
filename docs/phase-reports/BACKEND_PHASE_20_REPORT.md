# Backend Phase 20 Report: Production Deployment and Final Audit

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Decision:** [TECHNICAL_DECISIONS TD-092](../TECHNICAL_DECISIONS.md)
- **Guide:** [DEPLOYMENT.md](../DEPLOYMENT.md) · **Review:** [FINAL_AUDIT.md](../FINAL_AUDIT.md)

## Goal (master instruction)

Prepare the backend for production: production Docker configuration, Docker Compose services,
environment separation, secure configuration, database migrations, health checks, logging,
monitoring, a backup strategy, deployment documentation and a rollback strategy; then a complete
architecture and security review. Deliverable: a documented, tested, deployable
production-oriented backend.

## What was built, by requirement

| Requirement | Built | Where |
|---|---|---|
| Production Docker configuration | Multi-stage image from `uv.lock` exactly; models inside, every file checked against a pinned SHA-256; user 10001; code read-only; health check; build-time commit label | `backend/Dockerfile`, `backend/.dockerignore`, `backend/app/prefetch.py` |
| Docker Compose services | `postgres`, `redis`, `migrate`, `api`, `worker` (+ `jaeger`, `prometheus`, `grafana` in a profile); internal data network; read-only containers without capabilities; memory limits | `docker-compose.prod.yml` |
| Environment separation | Development, test and production differ in settings file, models, jobs, docs and database user; a separate Compose project, volumes and networks | DEPLOYMENT.md "Environments" |
| Secure configuration | Production refuses 14 unsafe settings at startup; secrets generated and never printed; each container gets only its settings; least-privilege database role; HSTS; database TLS settings; trusted proxy address | `app/core/config.py`, `deploy/make_env.py`, `app/db/app_role.py` |
| Database migrations | `migrate` runs `alembic upgrade head` and maintains the app role before the API and worker may start; additive rule; downgrade tested in the image | `docker-compose.prod.yml`, DEPLOYMENT.md |
| Health checks | Liveness (now with `commit`), readiness, PostgreSQL, Redis and worker checks; Compose waits on them | `app/api/v1/endpoints/health.py`, Compose file |
| Logging | JSON on standard output with request and trace IDs, rotated by Docker (5 × 10 MB) | Compose `x-logging` |
| Monitoring | The Phase 17 stack as a production profile, reachable on the server only | Compose profile `observability` |
| Backup strategy | Checked database dump and uploads archive, optional retention, schedule and off-site guidance | `deploy/backup.sh`, `deploy/restore.sh` |
| Deployment documentation | First deployment, proxy and TLS, secrets and rotation, operations, checklist, troubleshooting | `docs/DEPLOYMENT.md` |
| Rollback strategy | Image tags per release; tested rollback; migration downgrade or restore | DEPLOYMENT.md "Rolling back" |
| Architecture and security review | Ten rules, OWASP API Top 10, LLM risks, deployment findings, residual risks | `docs/FINAL_AUDIT.md` |

Also delivered: the items SECURITY.md had deferred to Phase 20 (a job time limit, the
least-privilege database user, database TLS, HSTS, verified model files), a smoke test, and a CI
job that builds the image, starts the stack, runs the smoke test and takes a backup on every
change.

## Findings and fixes

Found while building and testing the stack (details in FINAL_AUDIT.md):

| ID | Finding | Fix |
|---|---|---|
| F-20-1 (high) | Behind Docker's port every client looked the same: ten failed logins a minute from anyone would have blocked logins for everyone | Trust `X-Forwarded-For` only from the fixed network gateway (the proxy) |
| F-20-2 | The app used the database owner account | `knowrix_app` role, rows only |
| F-20-3 | No time limit per document job | 15-minute limit, clear failure message |
| F-20-4 | Model files not verified | Pinned SHA-256 per file; the build fails on any difference |
| F-20-5 | Every container received every secret | Each container gets only what it uses |
| F-20-6 | No HSTS | On every production response |
| F-20-7 | No TLS option for a hosted database | `KNOWRIX_DATABASE_SSL_MODE`, root certificate |
| F-20-8 | Unfixed `perl` vulnerabilities in the base image | Accepted, rebuild when fixed (KI-088) |

Mistakes made and caught on the way: the image's health check first used `/health` instead of
`/api/v1/health` (the stack reported the API unhealthy until it was fixed); a YAML merge
replaced the API's whole environment and dropped the database settings (caught by checking
`docker compose config` before starting).

## Results

| Check | Result |
|---|---|
| Full test suite | **509 passed** (321 unit, 188 integration); Ruff and format clean |
| Image | builds in about 2 minutes; 941 MB (Python packages 437 MB, models 87 MB); model checksums verified |
| Stack | every service healthy; smoke test **13 of 13** |
| Hardening (live) | user `knowrix`, read-only root filesystem, `cap_drop: ALL`, `no-new-privileges`, 1.5 GB limit; PostgreSQL and Redis: no published ports, internal network; API on 127.0.0.1:8080 only |
| Database role (live) | API and worker connect as `knowrix_app`; after a restore it still has row rights and no `CREATE` |
| Restore drill | deleted document back and searchable, later account gone; 16 to 20 s |
| Rollback drill | v1 → v2 → v1; 14 s; `/health` showed the old commit |
| Secrets | none in the image or its environment; the secret scan found nothing in the commits |
| Image scan | 0 fixable critical or high; 3 unfixed in Debian's `perl` (KI-088) |
| Memory at rest | API 428 MB, worker 434 MB, PostgreSQL 56 MB, Redis 5 MB |

### On GitHub (pull request #3, commit 44cc6b1)

| Job | Result | Time |
|---|---|---|
| Lint and format | ✅ | 8 s |
| Unit tests | ✅ | 39 s |
| Integration tests (1) and (2) | ✅ | 1 min 27 s, 1 min 24 s |
| Coverage | ✅ **91%** (7,456 statements) | 12 s |
| Dependency audit | ✅ | 27 s |
| Production image and smoke test (new) | ✅ image built on Linux, stack healthy, smoke test passed, backup checked | 1 min 6 s |
| Evaluation gate | ✅ (retrieval settings changed, so it ran) | 2 min 9 s |

## Not done (waiting for the user)

- **Hosting:** no server was chosen (a paid decision). The stack ran on this laptop's Docker
  Desktop; DEPLOYMENT.md covers a Linux server.
- **The real model:** answers, the judge and prompt-injection resistance still need the
  Anthropic API key and a budget approval (KI-057, KI-066).

## The backend, complete

All 20 phases of the master instruction are built: authentication, documents and versions,
ingestion of five formats, four chunking strategies, embeddings, dense, sparse, hybrid and
reranked retrieval, cited answers with abstention, evaluation, background jobs, caching and
limits, observability, a security and reliability audit, CI quality gates, and now a deployable
production stack with a final review.
