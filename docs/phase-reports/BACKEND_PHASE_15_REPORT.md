# Backend Phase 15 Report: Background Processing and Job Management

- **Date:** 2026-12-22
- **Status:** Complete
- **Commits:** `3b246d7` and `0db64b2` (code), documentation commit to follow

## Objective

Make document processing scalable and reliable (master instruction): Redis, Celery,
background ingestion, embedding jobs, job status, retries, dead letters, idempotent
processing, concurrency controls, worker monitoring; users can check processing status;
no duplicate processing or inconsistent indexing.

## Delivered

| Requirement | Evidence |
|---|---|
| Redis | `knowrix-redis` in `docker-compose.yml`: 127.0.0.1 only, password, append-only file |
| Celery | `app/worker.py`, `app/jobs/`: three queues, late acknowledgement, prefetch 1, thread pool (Windows) |
| Background ingestion | `ingestion` jobs in the worker; the API only saves and sends |
| Embedding jobs | a separate `embedding` job per version, retried on its own |
| Job status tracking | `GET /documents/{id}/status` lists the jobs (tries, error code, next try); `GET /jobs` for administrators |
| Retry policies | temporary failures: 3 tries, waits 30 s and 2 min; unreadable files fail at once |
| Dead-letter handling | `dead_lettered_at`; `GET /jobs?dead_letters=true`; `POST /jobs/{id}/retry` |
| Idempotent processing | claim under row locks: finished, not-yet-due and live running jobs are skipped |
| Concurrency controls | one job per version at a time, `KNOWRIX_WORKER_CONCURRENCY`, separate queues, one evaluation run at a time |
| Worker monitoring | `GET /jobs/workers` (workers, active jobs, queue lengths, counts); heartbeats; `queue` readiness check |
| Clean-up (promised for this phase) | hourly: refresh tokens expired over a day ago (KI-018), stored files no version uses (KI-021) |
| No inconsistent indexing | a document is `ready` only after every chunk has its vector; a final failure removes its chunks |
| Tests | 20 new (10 unit, 10 end-to-end, one with a real Celery worker); 425 in total |

## Verification (2026-12-22)

| Check | Result |
|---|---|
| Full test suite | **425 passed**, 0 failed, 0 skipped (146 against PostgreSQL) |
| Ruff, migration | clean; upgrade, downgrade, upgrade on a temporary database; `alembic check` clean |
| Worker killed while embedding | the job was taken over after the lease (try 2), `ready` 82 s after the kill |
| Redis stopped during an upload | 201, job kept queued; sent by the sweep once Redis was back, `ready` 12 s later |
| Security | Redis refuses connections without the password; the password and document text are in no log |
| Clean-up, live | 7 expired refresh tokens deleted; the one stored file in use kept |

## Problems met and how they were solved

- **A Celery deprecation failed the suite** (warnings are errors): queues are now set with
  `task_routes` instead of a task attribute.
- **The test worker read only the default queue**, so embedding jobs waited forever; it now
  reads all three, as the documented worker command does.
- **Uploads waited 8.8 s when Redis was down** while the send was retried; shortened to 2.8 s.
- **A safety check stopped a setup command** with nested quotes (it deleted nothing); the same
  steps ran from a script file instead.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Time limits per job | not available on Windows (KI-032, KI-071) |
| Retry waits and lease tuned from real load | Phase 17 monitoring (KI-072) |
| Real answers and judged metrics | still waiting for the API key (KI-057, KI-066) |

## Next

Phase 16 (Caching and Performance Engineering): caching where it helps, measured p50/p95
latency, throughput and cost per query.
