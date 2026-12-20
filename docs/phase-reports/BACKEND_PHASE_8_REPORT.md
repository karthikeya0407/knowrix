# Backend Phase 8 Completion Report: Dense Retrieval Engine

- **Date:** 2026-12-20 (started and finished the same day)
- **Status:** Complete. Built, tested, documented and committed by Claude, on the user's
  instruction of 2026-12-20 to complete every phase without waiting for approval phrases
  (the user is still asked for keys, payments and paid choices).
- **Commits:** `bc8e5ce` (code), documentation commit to follow

## Objective

Build semantic retrieval (master instruction): embed the question, search vectors, filter by
metadata, rank by similarity, return chunks with scores and their source, support top-K,
score thresholds and permission-aware filtering, and **evaluate retrieval independently**
with Recall@K, Precision@K, MRR and NDCG@K.

## Delivered

| Deliverable | Evidence |
|---|---|
| Retrieval package | `app/retrieval/` (no web framework): `base.py` (`SearchFilters`, `RetrievedChunk` shared by every retriever, `RetrievalResult`), `dense.py` (`DenseRetriever`) (TD-075) |
| Query embedding | The question is embedded in a worker thread with the chunks' own model and version, checked like chunk vectors (`validate_vectors`); optional model-specific prefix `KNOWRIX_EMBEDDING_QUERY_PREFIX` (TD-077) |
| Vector search and ranking | `EmbeddingRepository.nearest` through the per-model HNSW index; score = cosine similarity kept within 0–1; ranks 1..n; the row now carries the document's title, file name, type and version |
| Endpoint | `POST /api/v1/search`: `query` (1–1000 characters), `top_k` (1–50, default `KNOWRIX_SEARCH_DEFAULT_TOP_K` 10), `min_score`, `filters.document_ids`, `filters.content_types`; unknown fields refused ([API_DOCUMENTATION.md](../API_DOCUMENTATION.md#search-endpoints)) |
| Permission filtering | In the SQL query itself: the caller's documents (administrators: all, TD-045); newest version of ready documents only |
| Source of each result | chunk ID and text, document ID, title, file name, type, version, chunk index, character positions, page, section metadata |
| Metrics | `app/retrieval/metrics.py`: Precision@K, Recall@K, reciprocal rank, NDCG@K |
| Evaluation framework | `app/retrieval/evaluation.py`: question sets, evidence quotes located in the extracted text, relevance by covering at least half of a passage, per-question and averaged scores (TD-076) |
| Question set | `backend/evaluation/datasets/knowrix_docs_v1.json`: 45 paraphrased questions, 73 evidence passages in `docs/` at `f0aabfe` (public: the project's own documentation) |
| Experiments | `experiments/retrieval_evaluation.py`: `memory` (exact search; suites `models`, `chunking`) and `service` (through the live API, with latency) |
| Bug fix found by the evaluation | Request sessions close before background tasks (TD-078); a burst of uploads no longer exhausts the pool |
| Tests | 30 new (19 unit, 9 search end-to-end, 1 session regression, 1 setting); 279 in total |

Code size: `app/retrieval/` 364 lines; service, schemas and endpoint 163 lines; experiment
script 311 lines. **No migration** and **no new dependency**.

## Verification (2026-12-20)

| Check | Result |
|---|---|
| Full test suite | **279 passed**, 0 failed, 0 skipped, 37.29 s (91 against PostgreSQL) |
| Ruff | All checks passed |
| Regression test for the pool bug | failed before the fix (1 connection checked out), passes after |
| Corpus check | all 73 evidence quotes found exactly once in the pinned docs (`git archive f0aabfe`) |
| Service evaluation (live server, real model) | 23 documents ready in 39.8 s; 135 searches, 0 errors; recall@10 0.804, MRR 0.622, NDCG@10 0.614, identical to exact search; server p50 23.65 ms, p95 32.92 ms |
| Live check | upload → ready; the right chunk first (score 0.714, next 0.467); another user: 0 results, also when naming the document ID; no login 401; unknown field 422; delete 204; neither the question nor its words in the server log |
| Clean-up | the failed evaluation runs' 3 throwaway accounts, 30 failed documents and their files, and the 2 live-check accounts removed from the development database |

## Experiments (summary)

Full tables in [EXPERIMENT_LOG.md](../EXPERIMENT_LOG.md) EXP-E-2 and EXP-D-2.

| Configuration | recall@5 | recall@10 | MRR | NDCG@10 | Prepare s |
|---|---|---|---|---|---|
| **bge-small, recursive 512/64** (default) | 0.633 | **0.804** | 0.622 | 0.614 | 33.0 |
| bge-small + BGE query prefix | 0.644 | 0.767 | 0.622 | 0.600 | 33.0 |
| snowflake-arctic-embed-s without / with prefix | 0.207 / 0.656 | 0.363 / 0.781 | 0.197 / 0.678 | 0.215 / 0.645 | 29.0 |
| bge-base + prefix | **0.744** | **0.819** | 0.674 | **0.654** | 93.1 |
| all-MiniLM-L6-v2 | 0.622 | 0.689 | 0.586 | 0.563 | 10.1 |
| bge-small, recursive 512/64 not metadata-aware | 0.593 | 0.689 | 0.517 | 0.524 | 36.4 |
| bge-small, semantic 512/64 | 0.600 | 0.737 | 0.602 | 0.583 | 142.4 |

**Decisions:** the default model, prefix (none) and chunking stay. Following the document's
structure is worth 11.5 points of recall@10; a query prefix is part of some models (arctic)
and noise for bge-small; bge-base + prefix is better at five results but 3× slower and is
reconsidered after reranking (Phase 11). One passage in five is not in the top 10 by meaning
alone: the case for keyword and hybrid search (Phases 9–10).

## Security review

| Area | Status |
|---|---|
| Authentication | `POST /search` needs an access token (401 tested) |
| Authorization and isolation | Owner filter inside the SQL query; another user's document ID finds nothing and reveals nothing (tested, live-checked) |
| Input validation | length, range and list limits; content types from a fixed list; unknown fields refused (9 unit cases, 6 integration cases) |
| Privacy | the question is never logged or audited (checked in the live server's log) |
| Errors | model failure → 503 with a fixed message; database failure → the existing 503; no stack traces |
| Resource limits | `top_k` ≤ 50, query ≤ 1000 characters; no rate limit yet (KI-015, KI-036) |
| Secrets | none added; the evaluation script uses a random password it never prints; secret scan before each commit |

## Performance review

A search costs about 25 ms on the server (a third of it embedding the question); the service
loses nothing against exact search on 451 chunks. Experiments show embedding, not search, is
the cost that grows with the model (bge-base 3× slower). The pool fix removes a hard failure
under bursts of uploads. `hnsw.ef_search` was not tuned: it cannot change results at this
size (PERFORMANCE_REPORT, Backend Phase 8).

## Documentation

Updated: API_DOCUMENTATION (search endpoint with a real response), BACKEND_ARCHITECTURE
(retrieval package, flow, settings, tree), TECHNICAL_DECISIONS (TD-075 to TD-078),
EXPERIMENT_LOG (EXP-E-2, EXP-D-2, planned table), KNOWN_ISSUES (KI-046, KI-047, the fixed
pool bug), SECURITY, PERFORMANCE_REPORT, TESTING_REPORT, DATABASE_SCHEMA, BACKEND_ROADMAP
(Phase 8 delivered, Phase 9 preview), CHANGELOG, README, PROJECT_STATUS, this report.

## Problems met and how they were solved

- **The end-to-end evaluation failed with 503s after 30 s.** JSON logs showed `TimeoutError`
  on the pool. FastAPI closes request-scoped yield dependencies only after background tasks,
  so each upload held a connection during its processing run. A regression test reproduced it
  (1 connection checked out when background work starts); `scope="function"` fixed it
  (TD-078). Unit and integration tests could not have shown it, because the test client runs
  background tasks one by one before returning.
- **Successful uploads were missing from the access log** during that run: the access line is
  written when the response cycle ends, which includes background tasks. With the fix the
  session no longer waits, but the access line still comes after processing; noted, harmless.
- **Test mistakes in the first run** (hand-counted positions, a 60% overlap expected to be
  "not covered", the corpus test skipped because `git archive` ran in `backend/`), all fixed
  in the tests; the code was right.
- **The experiment printed nothing until it ended** (buffered output); waited for the run
  instead of starting timing-sensitive work beside it.
- **A failed evaluation run left documents behind;** the script now deletes everything it
  uploaded also when a step fails, and the leftovers were removed.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Keyword search and Experiment A (dense against sparse) | Phase 9 |
| Hybrid search, RRF (Experiment B) | Phase 10 |
| Reranking (Experiment C); revisit bge-base + prefix | Phase 11 |
| Final top-K with token budgets (Experiment F) | Phases 12–13 |
| Larger, multi-author, multi-format question sets; `hnsw.ef_search` on a larger corpus | Phase 14 (KI-046) |
| Calibrated scores / abstention thresholds | Phases 11 and 13 (KI-047) |
| Rate limiting of search | Phase 16 (KI-015, KI-036) |
| Delete `D:\p7-sandbox` and `D:\p7-onnx` | The user's action (KI-045) |
| Delete the old `C:\dev\knowrix` copy and `C:\dev\rag-platform` | Clean-up, Open (KI-006, TD-069) |

## Lessons learned

- **End-to-end runs find what unit tests cannot.** The pool exhaustion appeared only with
  real concurrency, on the first realistic workload; the test client's sequential background
  tasks hid it. The regression test now checks the property directly (no connection checked
  out), not the symptom.
- **Evidence passages instead of chunk IDs** made eight chunkings and seven model setups
  comparable on one question set, and a corpus test keeps the quotes honest.
- **A model's query instruction is part of the model:** the same setting is noise for one
  model and the difference between working and broken for another.
- **Measure before changing defaults:** two of three "obvious" improvements (query prefix,
  semantic chunking) were no better here, and the third (bge-base) costs 3× the CPU.

## Next

Phase 9 (Sparse Retrieval Engine): PostgreSQL full-text search over chunks with a GIN index,
phrases, codes and acronyms, the same filters and owner rule, and Experiment A against the
dense baseline on the same 45 questions.
