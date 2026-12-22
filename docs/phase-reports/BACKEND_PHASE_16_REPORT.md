# Backend Phase 16 Report: Caching and Performance Engineering

- **Date:** 2026-12-22
- **Status:** Complete
- **Commits:** `809828f` and `c45ad6e` (code), documentation commit to follow

## Objective

Improve backend efficiency (master instruction): caching where useful, cache invalidation and
expiration, database optimization, connection pooling, async I/O, retrieval optimization,
batch processing, rate limiting; measure p50/p95 latency, throughput, error rate, resource
usage, token consumption and cost per query.

## Delivered

| Requirement | Evidence |
|---|---|
| Query embeddings cached | `CachingEmbedder`: by model version, a week |
| Retrieval results cached | `RetrievalCache`: all four searches and the retrieval step of answers |
| Frequently requested metadata | measured, not cached: `GET /documents` takes 18 ms, mostly HTTP and authentication; staleness would cost more than the gain (TD-087) |
| Other safely cacheable operations | answers to exactly the same request, replayed free and checked again |
| Cache invalidation | the searched documents' fingerprint from PostgreSQL in every key |
| Cache expiration | per kind: a week, 10 minutes, an hour |
| Database optimization | query plans of every search query (2–7 ms; no index needed at this size) |
| Connection pooling | SQLAlchemy pool (5 + 10) measured under four clients: no waits or errors; Redis clients pooled |
| Async I/O | password hashing moved off the event loop (KI-014); cache writes in the background |
| Retrieval optimization | cached results and vectors; the reranker remains the limit (KI-054) |
| Batch processing | already in place: documents embedded in batches of 32, vectors stored in one statement, all candidates reranked in one call, clean-up lookups in batches of 500 |
| Rate limiting | six groups, per address or user, 429 with `Retry-After` (TD-088) |
| Measurements | EXP-L-1: latency, throughput, errors, CPU, memory, tokens and cost per query, before and after |
| Also | storage quota and daily spending limit per user; `GET /system/stats` |
| Tests | 18 new (9 unit, 9 end-to-end); 443 in total |

## Results (EXP-L-1)

| | Before | After, new question | After, repeated |
|---|---|---|---|
| Reranked search, p50, one client | 466 ms | 469 ms | **19 ms** |
| Reranked searches per second, four clients | 2.5 | 2.5 | **106** |
| Answer, p50, one client (stand-in model) | 486 ms | 506 ms | **62 ms** |
| Estimated cost per answer | $0.0075 | $0.0075 | **$0** |
| Errors | 0 | 0 | 0 |

## Verification (2026-12-22)

| Check | Result |
|---|---|
| Full test suite | **443 passed**, 0 failed, 0 skipped (155 against PostgreSQL) |
| Ruff, migrations | clean; no migration this phase (`alembic check` clean) |
| Cached results equal fresh ones | tested for all four searches and for answers |
| Load test | before twice, after with an emptied cache per run; 0 errors |

## Problems met and how they were solved

- **The first after run was not cold** at four clients: the one-client run had filled the
  cache. The load test now empties the cache before every run.
- **A cache miss cost 5–10 ms** on fast searches (Redis through Docker Desktop's network);
  writes now happen in the background, and the remaining cost is recorded (KI-076).
- **Test files with the same name** collided a third time; pytest now imports by path.
- **A search test depended on what other tests left** in the shared database; it now names
  its documents.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Faster reranking for new questions | the CPU limits it (KI-054); production hardware in Phase 20 |
| Upload and ingestion measurements on real files | Phase 20 |
| Real token and cost figures | waiting for the API key (KI-057) |

## Next

Phase 17 (Observability and Monitoring): traces, metrics and dashboards.
