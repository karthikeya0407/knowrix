# Backend Phase 18 Report: Security and Reliability Testing

- **Date:** 2026-12-22 to 2026-12-23
- **Status:** Complete
- **Commits:** `6c184aa` (code), documentation commit to follow
- **Deliverable:** [SECURITY_RELIABILITY_REPORT.md](../SECURITY_RELIABILITY_REPORT.md)

## Objective

Audit the backend against realistic failure scenarios (master instruction): invalid
authentication, unauthorized requests, cross-user document access, malicious and oversized
uploads, invalid requests, SQL injection, rate-limit bypass, database and Redis disconnection,
model timeouts, worker crashes, duplicate jobs, partial ingestion failures; implement
protections and recovery; write a security and reliability test report.

## Delivered

| Item | Evidence |
|---|---|
| All 14 scenarios tested | the report's table: protection, automated tests, live checks, result |
| Systematic tests | 31 protected route pairs × 10 bad tokens; 12 administrator pairs; 9 document pairs as another user; every route with malformed input; generated from the OpenAPI schema |
| Protections added | database connect (5 s) and statement (60 s) timeouts; an overall answer deadline, also streamed; security headers; IDs and headers on 500s; JSON-only jobs |
| Scans | Ruff security rules; `pip-audit` (one finding, not reachable); review of SQL built from strings (one safe case) |
| Live checks | PostgreSQL restarted (47/47 requests fine) and stopped for 8 s (503, then automatic recovery) |
| Tests | 21 new (4 unit, 17 end-to-end); 473 in total |

## Findings

| # | Finding | Fixed |
|---|---|---|
| F1 | An unreachable database made requests wait about 130 s | yes: about 7 s now |
| F2 | No overall limit on waiting for the model | yes |
| F3 | 500 responses without request ID (KI-007) | yes |
| F4 | No security headers | yes (HSTS with HTTPS in Phase 20) |
| F5 | JSON-only jobs only by default | pinned |
| F6 | Pillow flaw without a fix | not reachable; watch (KI-084) |

## Problems met and how they were solved

- **The route list was empty** at first: this FastAPI version includes routers lazily, so the
  tests now read the routes from the OpenAPI schema (the same list clients see).
- **A replacement in a test file removed more than intended** (two tests and half of a third);
  they were restored from the written version and all pass.
- **The decompression bomb was too small** to reach the 200 MB limit; it now expands to 250 MB
  from 0.24 MB, built in pieces so the test stays light.

## Remaining risks

Prompt injection against the real model (needs the API key), no TLS yet (Phase 20), limits let
through when Redis is down, no time limit per parse on Windows, dependency audit only by hand
until CI (Phase 19). Details in the report.

## Next

Phase 19 (API Testing and Automated Quality Gates): CI on GitHub Actions.
