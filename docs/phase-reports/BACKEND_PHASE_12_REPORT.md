# Backend Phase 12 Report: Context Assembly and LLM Integration

- **Date:** 2026-12-21
- **Status:** Built and tested with a stand-in model. **Not yet run against the real model:**
  the user's Anthropic API key could not be saved on 2026-12-21, and the user chose to continue
  with Phase 13 meanwhile. The real-model check (first answers, latency, tokens, cost) and
  Experiment I are done as soon as the key is saved (KNOWN_ISSUES KI-057).
- **LLM provider:** Claude (Anthropic), the user's choice on 2026-12-21.
- **Commits:** `12b1221` (code), documentation commit to follow

## Objective

Generate evidence-grounded answers (master instruction): context selection, ordering, token
budget and deduplication; prompt templates; an LLM provider abstraction with request handling,
structured response validation, streaming, token and cost tracking, timeouts and retries.
Responses carry the answer, source citations, document references, supporting passages and
uncertainty, and never present unsupported information as verified fact.

## Delivered

| Requirement | Evidence |
|---|---|
| Context selection, ordering, deduplication, token budget | `select_context`: the retrieval step's 8 best chunks (hybrid + reranking), repeats and > 50% overlaps dropped, reranker order kept, ≤ 3,000 approximate tokens |
| Prompt templates | `prompts.py`: versioned system prompt `answer-v1` (documents only, a fixed "not found" sentence, document text is data not instructions), one citable `document` block per chunk, history as plain text |
| LLM provider abstraction | `LLMProvider` with `AnthropicProvider` (official `anthropic` SDK) and `FakeLLMProvider` (deterministic, no network); chosen by `KNOWRIX_LLM_PROVIDER`; held per process |
| Request handling, timeouts, retries | async streaming request with model, effort, `max_tokens`, system prompt; the SDK's retries (2) and timeout (120 s); errors split into temporary (503) and configuration (503, logged as errors); no credentials fail locally before anything is sent |
| Refusals | server-side refusal fallback (`fallbacks: "default"`); a refusal becomes status `refused`, never an answer |
| Structured response validation | Citations API (structured citations with exact character ranges) + `check_answer`: every citation re-verified against its chunk; segments, unsupported claims, five statuses; the API response is a validated Pydantic model. JSON output mode was not used: the API refuses it with citations |
| Streaming | `stream: true`: Server-Sent Events (`sources`, `delta`, `citation`, `done`, `error`) |
| Token and cost tracking | input, output and cache tokens and the cost in USD (from `KNOWRIX_LLM_PRICES`) saved per answer and returned |
| Answer, citations, document references, passages, uncertainty | `ChatResponse`: `answer`, `segments`, `citations` (quote, document, version, page, section, positions in the version text and in the answer), `sources`, `uncertainty` |
| No unsupported text as verified fact | uncited claims marked `supported: false` and listed; `unverified` / `partially_supported` statuses; no model call without context |
| Conversations | `POST /chat` with `conversation_id` for follow-ups (last 3 exchanges); `GET /chat/conversations`, `/{id}`, `/{id}/messages`; owner only; citations survive document deletion |
| Storage | migration `2b4cc2151ef0` (cost, cache tokens, stop reason, metadata; citation positions) |
| Credentials | `KNOWRIX_ANTHROPIC_API_KEY` (optional, ignored `.env`) or the SDK's own; `scripts/set_anthropic_key.ps1` saves a key from a hidden prompt |
| Tests | 20 new (13 unit, 7 end-to-end); 342 in total |

Code size: `app/generation/` and the chat service, repositories, schemas and endpoints: 1,595
lines. **New dependency:** `anthropic` 2.23.0 (with `jiter`, `docstring-parser`, `sniffio`).

## Verification (2026-12-21)

| Check | Result |
|---|---|
| Full test suite | **342 passed**, 0 failed, 0 skipped (117 against PostgreSQL) |
| Ruff | All checks passed; formatting clean |
| Migration | upgrade, downgrade, upgrade; `alembic check` clean |
| Claude provider | tested against a stub of the SDK's stream (request fields, events, final message, errors) and against a closed local port without credentials; **no real request** |
| Live check (stand-in) | cited answer; streaming over HTTP; follow-up; another user 404 / empty list; 401; citation kept after the document was deleted; question absent from the log |
| Live check (Claude, no credentials) | 503 with the fixed message; log names the missing credentials; nothing sent |

## Security review

| Area | Status |
|---|---|
| Authentication and ownership | all chat endpoints need a token; conversations owner-only (tested, live-checked) |
| Grounding | citations re-verified; unsupported claims flagged; no model call without context |
| Prompt injection | documents passed as data with an explicit rule; no tools for the model; adversarial testing in Phase 18 |
| Input validation | question ≤ 2000 characters; model, prompt and sampling cannot be set per request |
| Credentials | never in Git or code; `SecretStr`; hidden-prompt helper; local failure without credentials |
| Data leaving the machine | only questions, selected chunks and recent exchanges, to Anthropic, when answering |
| Privacy | questions and answers never logged |
| Cost | capped `max_tokens`, cost per answer recorded; per-user limits in Phase 16 |
| Secrets | secret scan before each commit |

## Performance review

Not measurable without the real model. Retrieval for an answer took 224 ms on the live server;
Claude's generation will dominate, so answers stream and the context is capped (KI-057).

## Documentation

Updated: API_DOCUMENTATION (chat endpoints, streaming events, a live response from the stand-in),
BACKEND_ARCHITECTURE (generation package, chat flow, settings, tree), TECHNICAL_DECISIONS
(TD-083), KNOWN_ISSUES (KI-057 to KI-061), SECURITY, PERFORMANCE_REPORT, TESTING_REPORT,
DATABASE_SCHEMA, EXPERIMENT_LOG (Experiment I status), BACKEND_ROADMAP (Phase 12 built, Phase 13
preview), CHANGELOG, README, PROJECT_STATUS, this report.

## Problems met and how they were solved

- **Citations and structured output cannot be combined** (the API refuses it). Answers use the
  Citations API, whose citations are structured and guaranteed to point into the documents, and
  Knowrix validates them again; the response itself is a validated model.
- **A streamed response outlives the request's database session** (TD-078). The streaming path
  saves with a session of its own.
- **Missing credentials surfaced as a plain `TypeError`** from the SDK, which would have been a
  500. Caught and turned into a configuration error (503 and a clear log line); tested against a
  closed local port so nothing could be sent.
- **The API key did not reach `backend/.env`.** Several attempts on 2026-12-21 (editing in VS Code,
  a PowerShell one-liner reported as successful) left the file unchanged as seen by the app.
  A helper script with a hidden prompt was added and started in the app's Terminal panel; the
  user chose to continue without the key for now.

## Incomplete or deferred work

| Item | Status |
|---|---|
| First real answers: quality, latency, tokens, cost | Waiting for the API key (KI-057) |
| Experiment I (context budgets) | Waiting for the API key and the user's budget approval |
| Follow-up questions rewritten for retrieval | Open (KI-058) |
| Measured abstention, conflicting and outdated evidence | Phase 13 (KI-059) |
| Per-user answer limits | Phase 16 |
| Unused experiment models (~2.5 GB) in `backend/.models/` | The user's clean-up (KI-055) |
| Delete `D:\p7-sandbox` and `D:\p7-onnx` | The user's clean-up (KI-045) |

## Lessons learned

- **Let the platform do the grounding, then check it anyway.** The Citations API returns exact
  quotes and positions; re-checking them costs nothing and catches any mismatch before a user
  sees it.
- **Design for "no key" from the start.** A deterministic stand-in made every path testable,
  including streaming, refusals and failures, without spending money or depending on a network.
- **Test what happens without credentials before trying with them.** It found a 500 waiting to
  happen and proved that nothing leaves the machine.

## Next

Phase 13 (Citation and Abstention Engine): evidence sufficiency checks before generation,
abstention after it, conflicting and outdated evidence, built on the retrieval scores (local)
and measured on answers once the key exists.
