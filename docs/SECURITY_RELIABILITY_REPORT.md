# Security and Reliability Test Report

- **Date:** 2026-12-22 to 2026-12-23 (Backend Phase 18, carried out by Claude)
- **Code:** `6c184aa` (after the fixes below); 473 automated tests, all passing
- **Scope:** the backend API, the background worker and their dependencies (PostgreSQL, Redis,
  the language model), on the development laptop. Not in scope: the hosting (Phase 20), the
  frontend (not built), the behaviour of the real model (no API key yet).

## How the audit was done

1. **Review:** every scenario of the master instruction was traced through the code, together
   with the security rules of Phase 3 (secrets, validation, rate limits, document access,
   tokens).
2. **Systematic tests** that run on every commit (`tests/integration/test_security_audit.py`,
   `tests/integration/test_reliability.py`, `tests/test_hardening.py`). They take the list of
   routes from the app's own OpenAPI schema, so a new endpoint is covered automatically.
3. **Live failure checks** against the running server, worker and containers.
4. **Scanners:** Ruff's security rules (`S`, the Bandit checks) on all code, `pip-audit` on all
   345 locked dependencies, a search for SQL built from strings, and the secret scan run before
   every commit.

## Results by scenario

| Scenario | Protection | Evidence (automated unless marked live) | Result |
|---|---|---|---|
| Invalid authentication | Tokens signed with HS256 only, expiry, issued-at, subject and type required; user re-read on every request; refresh tokens rotated, reuse revokes the family | `test_every_protected_route_refuses_missing_forged_and_expired_tokens`: 10 kinds of bad token (missing, garbage, expired, wrong key, `alg: none`, HS512, refresh type, no expiry, unknown user, subject not a UUID) on all 31 protected route and method pairs, each 401 `authentication_failed` with `WWW-Authenticate`; `test_a_disabled_account_is_refused_everywhere_at_once`; Phase 3 token tests | ✅ |
| Unauthorized requests | `require_role("administrator")` on evaluation, jobs and system routes; administrators made only by the server command | `test_administrator_routes_refuse_ordinary_users` (all 12 administrator route and method pairs: 403); Phase 3 role tests | ✅ |
| Cross-user document access | Every document query filtered by owner in SQL; another user's document answers 404, as if it did not exist | `test_another_users_document_does_not_exist_on_any_document_route` (all 9 route and method pairs with `{document_id}`, including upload of a new version and deletion; the document is unchanged afterwards); search and chat with the other user's document id as a filter find nothing; conversations private; caches keyed by user | ✅ |
| Malicious file uploads | Type proven by content, not name; stored under random names inside the upload folder; names stripped of folders and control characters; DOCX expansion limited before parsing; HTML scripts dropped | `test_malicious_uploads_are_refused_or_stored_harmlessly`: a program named `.pdf`, an ELF file named `.txt`, ZIP, PNG, SVG with a script, `report.pdf.exe`, a fake DOCX (all 415 or 422); a DOCX expanding to 250 MB from 0.24 MB (fails `too_large` before expansion); `..\..\..\evil<RLO>gnp.html` stored harmlessly, its script not in the text | ✅ |
| Oversized files | 25 MB per file, checked while the body arrives; page limit; per-user storage quota | Phase 4 and 16 tests (`test_huge_request_is_stopped_while_it_arrives`, `test_file_over_the_limit_is_refused`, `test_uploads_stop_at_the_storage_quota`, `test_pdf_with_too_many_pages_is_refused`) | ✅ |
| Invalid API requests | Pydantic schemas with `extra="forbid"`, length and range limits; one error format; input never echoed | `test_malformed_requests_never_cause_a_server_error`: 9 malformed bodies (empty, wrong types, 200,000-character strings, injection-shaped objects, lone surrogates) plus broken JSON, invalid UTF-8 and 3,000 levels of nesting, on every protected route as an administrator: never a 5xx, never a stack trace; bad paging and ids 422 | ✅ |
| SQL injection | Every query built by SQLAlchemy with bound parameters; keyword search turns words into lexemes with PostgreSQL's own parser; the one formatted statement (`SET LOCAL hnsw.ef_search`) takes an integer from a validated setting | `test_sql_injection_payloads_are_treated_as_plain_text`: 8 payloads (quotes, `DROP TABLE`, `UNION SELECT`, `pg_sleep`, tsquery operators) in all four searches, chat, login and document titles: no error, no other user's data, titles stored literally, the users table unchanged; code review (one f-string, safe) | ✅ |
| Rate-limit bypass | Limits counted per connection address (forwarding headers ignored) and per user id (not per token) | `test_rate_limits_cannot_be_bypassed`: spoofed `X-Forwarded-For` and `X-Real-IP`, the email in capitals, two tokens of one user, another endpoint of the same group: all still counted. Live (Phase 17): 10 failed logins, then 429 | ✅ |
| Database disconnection | 503 with a fixed message; **new:** connections time out after 5 s, statements after 60 s; connections tested before reuse | `test_an_unreachable_database_gives_503_and_no_details`; Phase 2 tests for a lost connection and a full pool. **Live:** PostgreSQL restarted under requests: all 47 succeeded (slowest 0.57 s); stopped for 8 s: 503 `service_unavailable`, readiness 503, then back to 200 on its own | ✅ after fix F1 |
| Redis disconnection | Jobs stay queued in PostgreSQL and are sent again by the sweep; the cache and rate limits step aside for 30 s (breaker); readiness reports the queue | `test_an_unreachable_redis_slows_nothing_and_loses_no_job` (upload 201, job queued, searches answer, the queue check fails); Phase 15 and 16 tests. **Live (Phase 15):** Redis stopped, upload accepted, the job ran 12 s after Redis returned | ✅ |
| LLM timeouts | The SDK's timeout (120 s) and 2 retries; **new:** an overall deadline per answer, also for streamed answers (only the model's time counts) | `test_a_model_that_times_out_gives_503_or_an_error_event` (JSON 503, streaming an `error` event); `test_a_hanging_model_is_cut_off_at_the_deadline` (a model that never answers: cut off in under 5 s); `test_a_stream_past_its_deadline_is_cut_off` | ✅ after fix F2 |
| Worker crashes | Late acknowledgement; heartbeats every 15 s; a job silent for 120 s is taken over, or dead-lettered after its last try; the sweep sends lost work again | Phase 15 tests (`test_an_abandoned_job_is_taken_over`, `test_a_job_abandoned_on_its_last_try_is_dead_lettered`, `test_the_sweep_sends_lost_jobs_again_and_closes_dead_runs`). **Live (Phase 15):** the worker killed while embedding; the next one finished the job (try 2) | ✅ |
| Duplicate jobs | Jobs claimed under row locks (document, then job); finished, not yet due or freshly running jobs skipped; one active job per version | `test_processing_the_same_document_twice_at_once_starts_one_job` (4 requests at the same moment: one 202, three 409, one queued job); Phase 15 tests for a repeated message and a running job | ✅ |
| Partial ingestion failures | Reading and embedding are separate jobs; a final failure removes the version's chunks and blocks; a crash is recorded on the job | `test_a_crash_while_saving_leaves_nothing_half_done` (an error halfway through saving: document `failed`, reason `unexpected`, no chunks left); Phase 5, 7 and 15 tests for unreadable files, model failures, retries and dead letters | ✅ |

## Findings and fixes

| # | Finding | Severity | Fix |
|---|---|---|---|
| F1 | With the database unreachable, requests waited about **130 seconds** before failing (no connect timeout; on Windows a connection to an unreachable address takes that long) | High (availability) | `KNOWRIX_DATABASE_CONNECT_TIMEOUT_SECONDS` (5) and `KNOWRIX_DATABASE_STATEMENT_TIMEOUT_SECONDS` (60); the same check now answers in about 7 s |
| F2 | No overall limit on how long one answer may wait for the model (only the SDK's per-attempt timeout) | Medium | an overall deadline (the SDK's timeouts and retries plus 5 s); streamed answers cut off per event |
| F3 | 500 responses had no `X-Request-ID` (KI-007) | Low | the 500 handler adds the request and trace IDs |
| F4 | No security headers | Low (an API; matters once a browser frontend exists) | `nosniff`, `X-Frame-Options: DENY`, `no-referrer`, `Cross-Origin-Opener-Policy`, `Permissions-Policy`, and `Content-Security-Policy: default-src 'none'` except on `/docs`; on 500s too |
| F5 | Celery's message format was JSON by default only | Informational | `task_serializer` and `accept_content` pinned to JSON |
| F6 | `pip-audit`: Pillow 13.0.0, CVE-2026-137940 (ImageMath integer division crash with a crafted TIFF); no fixed release yet | Low here | not reachable: Knowrix never calls ImageMath and refuses image uploads; Pillow is only a dependency of pdfplumber and fastembed. Upgrade when a fix is released (KI-084) |

Ruff's security rules report nothing; the secret scan has found no secret in any commit.

## Remaining risks

| Risk | Status |
|---|---|
| Prompt injection through documents: the prompt treats documents as data, citations are checked, uncited answers are withheld; how well Claude resists is unmeasured | Waiting for the API key (KI-057) |
| No TLS, HSTS or hosted secrets yet; the API must stay on 127.0.0.1 | Phase 20 |
| Rate limits are let through when Redis is down; sign-in limited per address, not per account | Accepted (KI-075) |
| No time limit for a single stuck parse on Windows | Accepted (KI-032, KI-071) |
| Dependency scanning only by hand so far | Phase 19 (CI) |
| A statement timeout of 60 s could stop a very large administrative query (none exists today) | Accepted (KI-085) |

## Reproducing

From `backend/`, with Docker running:

```powershell
uv run python -m pytest -q tests/integration/test_security_audit.py tests/integration/test_reliability.py tests/test_hardening.py
uv run ruff check --select S .
uv export --format requirements-txt --no-hashes --no-emit-project > requirements.txt
uv run --with pip-audit python -m pip_audit -r requirements.txt --no-deps
```
