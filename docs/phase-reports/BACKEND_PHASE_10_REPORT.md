# Backend Phase 10 Completion Report: Hybrid Retrieval and RRF

- **Date:** 2026-12-20 (started and finished the same day)
- **Status:** Complete. Built, tested, documented and committed by Claude, on the user's
  instruction of 2026-12-20 to complete every phase without waiting for approval phrases
  (the user is still asked for keys, payments and paid choices).
- **Commits:** `56c016d` (code), documentation commit to follow

## Objective

Combine semantic and lexical retrieval (master instruction): parallel dense and sparse
retrieval, result normalisation, Reciprocal Rank Fusion, configurable fusion parameters,
duplicate removal, permission filtering and top-K selection; compare dense-only, sparse-only
and hybrid retrieval and record actual benchmark results.

## Delivered

| Requirement | Evidence |
|---|---|
| Parallel dense and sparse retrieval | `HybridRetriever` runs both with `asyncio.gather`, each in its own session from the app's session factory (`SessionFactoryDep`); timings show them overlapping (TD-081) |
| Result normalisation | `fusion.normalise` (min-max per list) for the weighted method; RRF needs none (ranks only) |
| Reciprocal Rank Fusion | `fusion.reciprocal_rank_fusion`: Σ weight / (k + rank); the default |
| Configurable fusion parameters | method, RRF k, candidates per retriever, weights: settings `KNOWRIX_SEARCH_HYBRID_*`, `KNOWRIX_SEARCH_RRF_K`, and per request (`fusion`); weight 0 skips a retriever |
| Duplicate removal | one result per chunk, with every retriever's rank and score (`sources`); deterministic ties |
| Permission filtering | both retrievers apply the shared visibility rule and filters before fusion |
| Top-K selection | each retriever contributes max(candidates, top_k); the fused list is cut to top_k |
| Endpoint | `POST /api/v1/search/hybrid` ([API_DOCUMENTATION.md](../API_DOCUMENTATION.md)) |
| Benchmarks | `experiments/fusion_variants.py` (Experiment G, EXP-G-1); `retrieval_evaluation.py service --retriever hybrid dense sparse` (Experiment B, EXP-B-1) |
| Tests | 14 new (9 unit, 5 end-to-end); 309 in total |

Code size: `fusion.py` 138 lines, `hybrid.py` 138, experiment script 182. **No migration and
no new dependency.**

## Verification (2026-12-20)

| Check | Result |
|---|---|
| Full test suite | **309 passed**, 0 failed, 0 skipped (105 against PostgreSQL) |
| Ruff | All checks passed; formatting clean |
| Hand-checked fusion | RRF and weighted scores worked out by hand; every live `sources` rank equals that retriever's own `POST /search` rank, every score equals Σ 1/(60 + rank) (integration test) |
| Experiment B on the live server | 2 runs, 0 errors; hybrid reproduces the offline variant |
| Live check | the chunk answering both halves of a question first (rank 1 in both, score 2/61); weighted fusion; another user 0 results (also by ID); no login 401; both weights 0 → 422; question absent from the log |

## Experiments B and G (summary)

Full tables: [EXPERIMENT_LOG.md](../EXPERIMENT_LOG.md) EXP-G-1 and EXP-B-1.

| Retriever | Paraphrased (45): recall@10 / MRR | Keywords (25): recall@10 / MRR | All (70): recall@10 / MRR | Server p50 |
|---|---|---|---|---|
| Dense | 0.804 / **0.622** | 0.793 / 0.479 | 0.800 / 0.571 | 18–20 ms |
| Sparse | 0.667 / 0.442 | 0.980 / **0.846** | 0.779 / 0.586 | 14–18 ms |
| **Hybrid (RRF 60, 20 each)** | **0.826** / 0.594 | **1.000** / 0.690 | **0.888** / **0.629** | 26–33 ms |
| Hybrid, min-max 0.5 : 0.5, 50 each (option) | 0.863 / 0.582 | 1.000 / 0.735 | 0.912 / 0.637 | — |

**Decisions:** standard RRF (k 60, 20 candidates each, weights 1 : 1) as the default; the
weighted method stays available. Hybrid finds the most evidence for both kinds of question;
its first place is weaker than the suited retriever's (KI-051), which reranking addresses.

## Security review

| Area | Status |
|---|---|
| Authentication | required (401 tested) |
| Authorization and isolation | visibility rule applied by each retriever before fusion; another user's document ID finds nothing (tested, live-checked) |
| Validation | fusion overrides bounded; both weights 0, unknown fields, `retriever` and `min_score` refused |
| Failure | model unavailable → 503, never a silent keyword-only answer under the hybrid name |
| Privacy | question never logged |
| Resource limits | two retrievers, ≤ 50 candidates each, ≤ 2 pooled connections per request (KI-052) |
| Secrets | none added; secret scan before each commit |

## Performance review

Fusion costs 0.1–0.5 ms. Hybrid search costs the slower retriever plus the slowdown of
sharing the machine: 26–33 ms p50 across two runs, against 32–38 ms for both run one after the
other. Timings varied by about 20% between runs on this laptop. On large corpora the keyword
side (KI-048) will dominate.

## Documentation

Updated: API_DOCUMENTATION (`POST /search/hybrid` with a real response), BACKEND_ARCHITECTURE
(modules, flow, settings, tree), TECHNICAL_DECISIONS (TD-081), EXPERIMENT_LOG (EXP-G-1,
EXP-B-1, planned table), KNOWN_ISSUES (KI-051 to KI-053), SECURITY, PERFORMANCE_REPORT,
TESTING_REPORT, DATABASE_SCHEMA (no migration), BACKEND_ROADMAP (Phase 10 delivered, Phase 11
preview), CHANGELOG, README, PROJECT_STATUS, this report.

## Problems met and how they were solved

- **One session cannot run two queries at once.** Each retriever gets its own session from
  the app's session factory, exposed to the endpoint as `SessionFactoryDep`.
- **A zero weight still let its retriever's chunks in at score 0.** A retriever with weight
  0 is now not run at all, so `dense_weight: 0` gives exactly the keyword order (tested).
- **First and second runs differed by one rank on one question.** Traced to the HNSW index
  being built in a different order on each upload (approximate search); recorded as KI-053.
- **Timings moved between runs** (hybrid 26.6 then 32.3 ms p50, the single retrievers too).
  Both runs are reported; per-step timings from the server log show where the time goes.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Better first places (cross-encoder reranking, Experiments C and H) | Phase 11 (KI-051) |
| `POST /search/retrieve` | Phase 11 |
| Hybrid under concurrent load | Phase 16 (KI-052) |
| Faster keyword search on large corpora | Phases 16 / 19 (KI-048) |
| Larger question sets | Phase 14 (KI-046) |
| Delete `D:\p7-sandbox` and `D:\p7-onnx` | The user's action (KI-045) |
| Delete the old `C:\dev\knowrix` copy and `C:\dev\rag-platform` | Clean-up, Open (KI-006, TD-069) |

## Lessons learned

- **Collect once, fuse many times.** Saving each retriever's top 50 from the live API let 23
  fusion variants be compared in seconds, on exactly the rankings production makes.
- **More evidence is not a better first place.** Fusion raised recall@10 everywhere and MRR
  overall, but on each question set the suited retriever still put the answer first more
  often: the metrics have to be read per question type, not only on average.
- **Parallel is not free.** Two concurrent retrievers each slowed down; the gain over
  running them in sequence was real but small. Measuring each step showed it.

## Next

Phase 11 (Cross-Encoder Reranking): rerank the hybrid candidates with a local cross-encoder,
measure Experiments C and H on both question sets, and add `POST /search/retrieve`.
