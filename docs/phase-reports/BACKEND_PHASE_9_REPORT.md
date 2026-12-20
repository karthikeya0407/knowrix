# Backend Phase 9 Completion Report: Sparse Retrieval Engine

- **Date:** 2026-12-20 (started and finished the same day)
- **Status:** Complete. Built, tested, documented and committed by Claude, on the user's
  instruction of 2026-12-20 to complete every phase without waiting for approval phrases
  (the user is still asked for keys, payments and paid choices).
- **Commits:** `15be0cf` (code), documentation commit to follow

## Objective

Build lexical search (master instruction): PostgreSQL full-text search with BM25-style
ranking, supporting tokenization, lexical matching, exact phrases, technical terms, product
codes, acronyms, rare keywords and search filters, **evaluated independently**, delivered as
a standalone sparse retrieval service.

## Delivered

| Requirement | Evidence |
|---|---|
| Tokenization | One SQL function, `knowrix_search_vector(text)`, for chunks and questions: PostgreSQL's `english` configuration (lower case, stemming, stop words) plus whole identifiers from `knowrix_identifiers(text)` (TD-079) |
| Storage and index | Stored generated column `chunks.search_vector` (computed by PostgreSQL on insert, never by the app) and GIN index `ix_chunks_search_vector`; migration `1e74b5a864ca` |
| Lexical matching | A chunk matches when it contains any of the question's words (OR); AND found nothing for 39 of 45 natural questions (EXP-A-1) |
| BM25-style ranking | BM25 (k1 1.2, b 0.75, configurable) computed in SQL from the stored vectors; word statistics only from the caller's own searchable chunks (`TextSearchRepository`, `bm25_query`) |
| Exact phrases | Words in double quotes must appear as that phrase (`phraseto_tsquery`); empty or stop-word-only phrases are dropped |
| Technical terms, codes, acronyms | Whole identifiers: `TD-075` → `td075`, `KNOWRIX_MAX_UPLOAD_BYTES` → `knowrixmaxuploadbytes`; acronyms and codes kept as words; keyword MRR 0.846 (EXP-A-2) |
| Rare keywords | BM25's inverse document frequency (tested with equal counts and lengths) |
| Search filters and permissions | The same rule as dense search, now one shared module (`search_scope.py`): owner (administrators: all), newest version of ready documents, document IDs, file types |
| Standalone service | `SparseRetriever` (no web code; same `RetrievedChunk` as dense); exposed as `POST /search` with `"retriever": "sparse"` (TD-080) |
| Independent evaluation | 25-question keyword set (`knowrix_keywords_v1.json`); `experiments/sparse_variants.py` (design, EXP-A-1); service mode with `--retriever dense sparse` (EXP-A-2); scaling measurement |
| Tests | 16 new (7 unit, 9 end-to-end), 3 extended; 295 in total |

Code size: `app/retrieval/` +147 lines, repositories +274 lines (BM25 query 225), migration 57,
experiment script 247. **No new dependency.**

## Verification (2026-12-20)

| Check | Result |
|---|---|
| Full test suite | **295 passed**, 0 failed, 0 skipped, 41.63 s (100 against PostgreSQL) |
| Ruff | All checks passed; formatting clean |
| Migration | applied, downgraded and applied again on the development database; `alembic check` clean; its SQL equals the module's (test) |
| Corpus check | all 35 keyword quotes (and the 73 earlier ones) found exactly once at `f0aabfe` |
| Experiment A on the live server | 0 errors; results identical to the design experiment, and identical again after the speed-up |
| Live check | `TRV-204` found first (BM25 1.77); `"business class"` returns only that phrase; another user: 0 results, also by document ID; no login 401; `min_score` with sparse 422; operator-only query 200; question, normalised code and phrase absent from the server log |

## Experiment A (summary)

Full tables: [EXPERIMENT_LOG.md](../EXPERIMENT_LOG.md) EXP-A-1 and EXP-A-2.

| Retriever | Paraphrased (45): recall@10 / MRR | Keywords (25): recall@10 / MRR | Server p50 |
|---|---|---|---|
| Dense (bge-small, HNSW) | **0.804** / **0.622** | 0.793 / 0.479 | 18 ms |
| Sparse (english + identifiers, BM25) | 0.667 / 0.442 | **0.980** / **0.846** | 14–16 ms |
| Sparse design alternatives: `ts_rank_cd` / AND matching | 0.530 / 0.294; 0.033 / 0.067 | 0.747 / 0.497; 0.627 / 0.537 | — |

**Decisions:** english + identifiers, OR, BM25 with standard parameters. Dense and sparse each
win where the other is weak, so hybrid retrieval (Phase 10) is measured next on both sets.

## Security review

| Area | Status |
|---|---|
| Query injection | the question is a bound parameter; each word is quoted before the tsquery is built; operator characters are text (unit and integration tests, live check) |
| Authorization and isolation | shared visibility rule; another user's document ID finds nothing; BM25 statistics only from the caller's chunks, so other users cannot change scores (tested) |
| Validation | `retriever` limited to two values; `min_score` refused with sparse; existing limits unchanged |
| Privacy | neither the question nor its words are logged (checked in the live server's log) |
| Errors | no new error paths; database errors keep the existing 503 |
| Resource limits | 1000-character questions, `top_k` ≤ 50; keyword search cost grows with matched chunks (KI-048); no rate limit yet (KI-015, KI-036) |
| Secrets | none added; secret scan before each commit |

## Performance review

At today's sizes both retrievers answer in under 20 ms on the server. Keyword search grows
linearly with the chunks one user can search: 10 ms at 451 chunks, 96 ms at 4,510, 435 ms at
22,550 (p50), because common words match about half the chunks and each matched word list is
read. Keeping only the question's words in C (`setweight` + `ts_filter`) cut 25–30%;
`MATERIALIZED` steps cut the first draft's 150–1500 ms to under 15 ms. The remaining fix
needs a real inverted index (KNOWN_ISSUES KI-048).

## Documentation

Updated: API_DOCUMENTATION (retriever choice, phrases, score scales, a real sparse
response), BACKEND_ARCHITECTURE (modules, flow, settings, tree), DATABASE_SCHEMA (column,
functions, migration, repositories), TECHNICAL_DECISIONS (TD-079, TD-080; TD-075 note),
EXPERIMENT_LOG (EXP-A-1, EXP-A-2, planned table), KNOWN_ISSUES (KI-048 to KI-050; KI-046),
SECURITY, PERFORMANCE_REPORT, TESTING_REPORT, BACKEND_ROADMAP (Phase 9 delivered, Phase 10
preview), CHANGELOG, README, PROJECT_STATUS, this report.

## Problems met and how they were solved

- **No BM25 in the database image.** Only `pg_trgm`, `unaccent`, `citext` and `vector` are
  available; BM25 is computed in SQL from the stored vectors, and a real BM25 index is
  reconsidered with the project's own database image (Phase 19).
- **The parser splits codes and names** (`TD-075` → `td`, `-075`; `ef_search` → `ef`,
  `search`). Whole identifiers are added as extra words; measured +0.09 keyword MRR.
- **The first BM25 query took up to 1.5 s on 451 chunks:** PostgreSQL inlined a CTE referenced
  once, so the per-word statistics ran for every row. `MATERIALIZED` fixed it (7–12 ms).
- **A test expected the rare word's chunk first** and got a one-token heading chunk: BM25's
  length normalisation. The test now compares like with like, and the effect is recorded
  (KI-049; 1 of 451 corpus chunks is that short).
- **Linear growth found by the scaling run.** The plan showed 56% of chunks matching a
  natural question; a C-level filter gave 25–30%, the rest is recorded with options (KI-048).

## Incomplete or deferred work

| Item | Status |
|---|---|
| Hybrid retrieval with RRF (Experiment B) and fusion parameters (Experiment G) | Phase 10 |
| Reranking (Experiment C) | Phase 11 |
| Faster keyword search on large corpora (inverted index or pruning) | Phases 16 / 19 (KI-048) |
| Languages other than English | when needed (KI-050) |
| Larger, multi-author question sets | Phase 14 (KI-046) |
| Delete `D:\p7-sandbox` and `D:\p7-onnx` | The user's action (KI-045) |
| Delete the old `C:\dev\knowrix` copy and `C:\dev\rag-platform` | Clean-up, Open (KI-006, TD-069) |

## Lessons learned

- **Test both kinds of question.** On paraphrased questions keyword search looked clearly
  worse; the keyword set showed where it is far better. One question set would have hidden
  half of the picture.
- **PostgreSQL inlines CTEs used once** (since version 12): a correlated subquery inside one
  ran per row. `MATERIALIZED` makes the intended order explicit.
- **Measure at more than one size.** 13 ms on the real corpus said nothing about 22,000 chunks;
  copying the corpus and reading the plan found the cost and its cause in minutes.
- **One definition for both sides.** The same SQL function normalises chunks and questions,
  and a test ties the migration to the module, so they cannot drift apart.

## Next

Phase 10 (Hybrid Retrieval and RRF): run dense and sparse search concurrently, fuse them with
Reciprocal Rank Fusion, remove duplicates, and compare dense, sparse and hybrid on both
question sets (Experiments B and G).
