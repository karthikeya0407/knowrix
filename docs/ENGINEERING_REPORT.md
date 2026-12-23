# Knowrix Engineering Report

- **Date:** 2026-12-23
- **Code:** the commit of this report's pull request (`main`)
- **Scope:** the whole project, from the first decision (Phase 0) to the deployable product: 20
  backend phases, 6 frontend phases, and the final benchmark in this report

## Summary

Knowrix answers questions from a person's own documents and shows, beside every statement, the
passage it came from, or says that the documents do not answer. Behind that sit a FastAPI
backend on PostgreSQL with pgvector, a retrieval pipeline whose every stage was chosen by
measurement on a 100-question benchmark, answers written by Claude with citations checked
against the passages, a decision rule that withholds answers when the evidence is weak, and a
React app built around one idea: the proof matters as much as the answer.

On the benchmark, the final retrieval pipeline finds the evidence for **78.6%** of answerable
questions in its top five passages (**88.8%** in the top ten), up from 60.5% for semantic search
alone. The abstention rule withholds **83%** of unanswerable questions while wrongly withholding
**6%** of answerable ones (held-out estimate). Searches answer in **25 to 33 ms** (328 ms with
reranking) on a laptop CPU, repeated ones in about 12 ms. The system is covered by **569
automated tests** (91% of the backend's code), gated by eight required CI checks including a
real-browser journey with an accessibility scan, and packaged as a hardened Docker Compose stack
with tested backup, restore and rollback.

What has **not** been measured: the real language model's answers. Every answer-quality figure
that depends on the model (faithfulness, citation correctness, judged relevance) waits for an
Anthropic API key; the pipeline around the model is measured, the model's writing is not.

## 1. The problem

Asking a language model about your own documents fails in two ways that matter more than
fluency: it states things the documents do not say, and it gives no way to check. Knowrix is
built so that neither can happen silently:

1. **Find the right passages** (retrieval), because an answer can only be as good as its evidence.
2. **Answer from those passages only**, citing the exact sentence behind each statement.
3. **Check the citations** before showing them, and withhold statements that cite nothing.
4. **Refuse to answer** when the evidence is too weak, and say why.
5. **Show the proof**: every cited passage beside the answer, the quoted words highlighted.

## 2. Architecture

```
 browser ──HTTPS──► reverse proxy (Caddy/nginx on the server)
                          │ 127.0.0.1:8080
             ┌────────────▼─────────────┐
             │ web: nginx (React app)   │──/api──┐
             └──────────────────────────┘        │
             ┌───────────────────────────────────▼──────────────────┐
             │ api: FastAPI                                          │
             │  auth · documents · search · chat · evaluation · jobs │
             │  services → repositories → PostgreSQL (pgvector)      │
             │  embeddings (bge-small, ONNX) · reranker (MiniLM int8)│
             │  answers: Claude (Anthropic SDK), citations checked   │
             └───────┬───────────────────────┬──────────────────────┘
                     │ jobs (Redis)          │ rows only (knowrix_app role)
             ┌───────▼────────┐      ┌───────▼────────┐   ┌───────┐
             │ worker: Celery │─────►│ PostgreSQL 18  │   │ Redis │
             │ read · chunk · │      │ + pgvector     │   │ queue │
             │ embed · eval   │      └────────────────┘   │ cache │
             └────────────────┘                           └───────┘
```

| Layer | Choice | Why (decision) |
|---|---|---|
| API | FastAPI, async SQLAlchemy 2.0, psycopg 3, Pydantic | typed contracts, async I/O while models run in threads (TD-017, TD-019, TD-025) |
| Storage | PostgreSQL 18 + pgvector (HNSW), full-text search for keywords | one database for rows, vectors and keywords; transactions across all three (TD-010, TD-024, TD-079) |
| Models | bge-small-en-v1.5 embeddings and MiniLM-L-6 int8 reranker on ONNX Runtime, local | no per-query cost, no data leaves for retrieval, fast enough on a CPU (TD-072, TD-082) |
| Answers | Claude through the official SDK, documents as citation-enabled blocks | exact quotes with positions, checkable (TD-083) |
| Jobs | Celery on Redis; job state in PostgreSQL | losing Redis loses no work; retries, leases, dead letters (TD-086) |
| Frontend | React 19, TypeScript, Tailwind 4, TanStack Query; nginx in production | one origin with the API, strict cookies and content policy (TD-093, TD-094) |
| Operations | Docker Compose, GitHub Actions, OpenTelemetry, Prometheus, Grafana | one server is enough; everything reproducible (TD-089, TD-091, TD-092) |

## 3. How each stage was decided

Every stage below was chosen by an experiment recorded in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md),
on the project's own documentation as the corpus (23 files, pinned to commit `f0aabfe`) and a
question set written for it: 45 paraphrased and 25 keyword questions with located evidence, and
30 questions the documents do not answer.

| Stage | Experiment | Result | Decision |
|---|---|---|---|
| Chunking | EXP-D-1, EXP-D-2 | recursive splitting keeps sentences, tables and sections intact; it also searched best | recursive, 512 tokens, 64 overlap, section-aware (TD-066) |
| Embeddings | EXP-E-1, EXP-E-2 | bge-small embeds the corpus in 20 to 29 s and matched larger models within noise; query prefixes did not help | bge-small, no prefix (TD-072, TD-077) |
| Keywords | EXP-A-1 | PostgreSQL full-text with identifiers kept, OR matching and BM25 scoring beat the built-in ranking | BM25 (k1 1.2, b 0.75) over `tsvector` (TD-079) |
| Dense or sparse | EXP-A-2 | neither wins alone: keywords win on exact terms, meaning on paraphrases | combine them |
| Fusion | EXP-G-1, EXP-B-1 | Reciprocal Rank Fusion (k 60, 20 candidates each) gives the most evidence in the top 10 | hybrid RRF (TD-081) |
| Reranking | EXP-C-1, EXP-H-1 | a cross-encoder over the best 10 lifts the top 3 clearly; 10 candidates keep most of the gain of 20 at half the time | MiniLM-L-6 int8, 10 candidates (TD-082) |
| Abstention | EXP-J-1 | the reranker's top score separates answerable from unanswerable questions; held-out over 20 splits: 83.5% withheld, 6.1% mistakes | withhold below a calibrated score, plus a check for unknown words (TD-084) |
| What is real | EXP-K-1 | paired bootstrap over 70 questions: reranking's top-3 gain is real, its MRR gain (+0.039) is within noise | compare runs question by question, never by means alone (TD-085) |
| Caching | EXP-L-1 | repeated reranked searches 470 ms → 20 ms; a cache miss costs 5 to 10 ms | cache question vectors, results and answers with document fingerprints (TD-087) |

### Final quality (benchmark, 70 answerable questions)

| Retriever | Recall@5 | Recall@10 | MRR | NDCG@10 |
|---|---|---|---|---|
| Dense (meaning) | 0.605 | 0.800 | 0.571 | 0.585 |
| Sparse (keywords) | 0.686 | 0.779 | 0.586 | 0.607 |
| Hybrid (RRF) | 0.721 | 0.888 | 0.629 | 0.657 |
| **Hybrid + reranking (what answers use)** | **0.786** | **0.888** | **0.667** | **0.689** |

These figures are re-measured on every change to retrieval by the CI evaluation gate
(`experiments/evaluation_gate.py`); the last run, on the Frontend Phase 6 pull request, matched
them exactly. Answers (stand-in model, so only retrieval-based measures are real): context
recall 0.843, abstention accuracy 0.91.

## 4. Final benchmark: performance

Measured 2026-12-23 on the production Docker stack, through the web server, on the development
laptop (12 CPU threads, Windows, Docker Desktop): the corpus uploaded through the API, then 40
benchmark questions per method, each method asked twice (cold, then repeated). Rate limits were
raised for the run only.

| Method | 1 user, cold: p50 / p95 | 1 user, repeated | 4 users, cold: p50 / p95, throughput | 4 users, repeated |
|---|---|---|---|---|
| By meaning | 32 / 36 ms | 12 ms | 64 / 327 ms, 50 req/s | 34 ms, 106 req/s |
| Exact words | 25 / 32 ms | 13 ms | 55 / 184 ms, 57 req/s | 31 ms, 129 req/s |
| Meaning and words | 31 / 38 ms | 14 ms | 93 / 120 ms, 41 req/s | 29 ms, 138 req/s |
| Best match (reranked) | 328 / 404 ms | 17 ms | 1,195 / 1,480 ms, 3.4 req/s | 32 ms, 122 req/s |

**Errors: 0** in every scenario. Peak resources during the runs: API 840 MiB and 8.7 CPU
cores (the reranker), worker 610 MiB (reading and embedding the 23 uploads), PostgreSQL 89 MiB,
Redis 10 MiB, web 17 MiB.

**Reading it:** the three fast methods scale with users; reranking does not, because the
cross-encoder uses every core for one query: about 3 cold reranked searches a second on this
CPU, whatever the concurrency. That is the system's throughput limit for new questions (KI-054);
repeated questions bypass it through the cache. A server with more cores, a GPU, or fewer
rerank candidates moves it.

## 5. Engineering practice

| Practice | Where |
|---|---|
| **Tests**: 514 backend (321 unit, 193 integration on real PostgreSQL), 52 frontend unit, 3 real-browser journeys | `backend/tests`, `frontend/src/**/*.test.tsx`, `frontend/e2e` |
| **Coverage**: 91% of backend statements | CI coverage job (floor 88%) |
| **Eight required checks** before anything merges into `main` | lint, unit, integration ×2, coverage, dependency audit, frontend, production image with smoke and browser tests |
| **Regression gates**: an OpenAPI contract snapshot (breaking changes named), the evaluation gate on retrieval changes, frontend types generated from the contract | Phase 19 |
| **Security**: tested on every route (forged tokens, other users' data, injection, malicious uploads, outages); a final OWASP review; least-privilege database role; hardened containers; strict content policy | [SECURITY_RELIABILITY_REPORT.md](SECURITY_RELIABILITY_REPORT.md), [FINAL_AUDIT.md](FINAL_AUDIT.md) |
| **Operations**: one-command deployment, checked backups, restore drill, rollback drill, monitoring | [DEPLOYMENT.md](DEPLOYMENT.md) |
| **Documentation**: 94 decisions with their alternatives, 97 known issues, 12 experiments, 27 phase reports | `docs/` |

## 6. What went wrong, and what it taught

The most useful findings came from running the real system, not from reading the code:

| Found by | Problem | Lesson |
|---|---|---|
| Reliability test (Phase 18) | an unreachable database made a login wait **132 s** | every dependency needs a connect timeout and a statement timeout |
| Production stack (Phase 20) | behind Docker's port every client looked the same: ten wrong passwords from anyone would have locked out everyone | test rate limits through the real network path, not in-process |
| Browser test (Frontend Phase 6) | the first answer of a new conversation could vanish when the address changed; hidden in unit tests because the fake API returned the saved answer | a fake that is too helpful hides bugs; test failure paths end to end |
| Browser test (Frontend Phase 6) | page loads shared the login rate limit, so reloading could sign a person out | rate-limit groups follow what users do, not URL prefixes |
| CI (Frontend Phase 3) | a test counting database connections failed now and then, after the health monitor was added | shared state in tests turns new features into flaky old tests |
| Load test (final benchmark) | the "cold" concurrent runs were secretly warm (cached by the run before) | check that a measurement measures what its label says |
| Windows Smart App Control | blocked some native tools (an older linter, Playwright's browser) | prefer pure-JavaScript tools or run in Docker; never weaken the protection |

## 7. Limitations

1. **The real model is unmeasured** (KI-057, KI-066, KI-095): answers, the judge, and resistance
   to instructions hidden in documents need the API key and a budget. This is the most important
   gap: the review says to close it before real users rely on answers.
2. **The benchmark is small and single-author** (KI-046, KI-062, KI-070): 100 questions on one
   corpus of Markdown documentation, written by the builder. Differences smaller than about 0.06 to 0.12 (by measure)
   cannot be detected; PDFs, scanned documents and other domains are untested.
3. **English only** (KI-050, KI-065): keyword search and abstention are tuned for English.
4. **One server** (KI-089): a deployment means a few seconds of downtime; no failover.
5. **Reranking throughput** (KI-054): about 3 new reranked searches a second on this CPU.

## 8. Next steps

1. **Run the real model** on the benchmark (answers, judge, injection tests) with a budget the
   owner approves; fix what it shows.
2. **Grow the benchmark**: PDFs and Word files, another domain, questions by other people.
3. **Host it**: any Linux server with Docker, behind a TLS proxy (DEPLOYMENT.md).
4. **Multilingual** search and abstention, if the users need it.

## By the numbers

| | |
|---|---|
| Phases | 20 backend + 6 frontend + this final phase (and Phase 0) |
| Code | 16,000 lines of backend Python, 4,100 lines of TypeScript and React |
| Tests | 569 automated (9,800 + 1,300 lines), 91% backend coverage |
| API | 37 operations under `/api/v1`, 22 tables, 9 migrations |
| Experiments | 12, each with a recorded decision |
| History | 73 commits, 10 merged pull requests, every one through eight required checks (from Phase 19 on) |
