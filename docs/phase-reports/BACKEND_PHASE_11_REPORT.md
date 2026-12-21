# Backend Phase 11 Completion Report: Cross-Encoder Reranking

- **Date:** 2026-12-20 to 2026-12-21
- **Status:** Complete. Built, tested, documented and committed by Claude, on the user's
  instruction of 2026-12-20 to complete every phase without waiting for approval phrases
  (the user is still asked for keys, payments and paid choices).
- **Commits:** `03d4f04` (code), documentation commit to follow

## Objective

Improve retrieval relevance (master instruction): candidate generation, cross-encoder model
integration, candidate scoring, ranking, top-N selection, configurable reranking and latency
tracking; compare retrieval quality before and after reranking. Deliverable: a configurable
reranking service.

## Delivered

| Requirement | Evidence |
|---|---|
| Candidate generation | hybrid search (TD-081) asked for max(candidates, top_k) fused chunks |
| Cross-encoder integration | `CrossEncoderReranker` (fastembed `TextCrossEncoder`, ONNX on the CPU, loaded on first use behind a lock, input cut at `KNOWRIX_RERANK_MAX_TOKENS`); int8 ms-marco MiniLM files registered (`QUANTIZED_MODELS`); `WordOverlapReranker` stand-in for tests (TD-082) |
| Candidate scoring | one score per (question, chunk), in a worker thread; errors become `RerankError` → 503 |
| Ranking and top-N | sorted by score, ties keep the fused order, first `top_k` returned; `sources` keep dense, sparse and fused places |
| Configurable reranking | `KNOWRIX_RERANK_ENABLED`, `_MODEL`, `_CANDIDATES` (10), `_MAX_TOKENS`, `_THREADS`, `_PROVIDER`; per request: on/off and candidate count |
| Latency tracking | `timings_ms`: every hybrid step, `rerank`, `total`; logged without the question |
| Service | `RerankedRetriever` (`app/retrieval/pipeline.py`) and `POST /api/v1/search/retrieve` |
| Before / after comparison | `experiments/rerank_variants.py` (EXP-C-1 / EXP-H-1) and the service evaluation (`--retriever retrieve hybrid`) |
| Tests | 13 new (8 unit, one with the real model; 5 end-to-end); 322 in total |

Code size: `rerank.py` 164 lines, `pipeline.py` 79, experiment script 146. **No migration and
no new dependency** (fastembed already includes cross-encoders).

## Verification (2026-12-21)

| Check | Result |
|---|---|
| Full test suite | **322 passed**, 0 failed, 0 skipped (110 against PostgreSQL) |
| Ruff | All checks passed; formatting clean |
| End to end | 0 errors; reranked MRR 0.629 / 0.736 against hybrid 0.594 / 0.690 |
| Live check | answering chunk first (3.06 against −11.4); switch off works; another user 0 results (also by ID); no login 401; a model name in the request 422; question absent from the log |

## Experiments C and H (summary)

Full tables: [EXPERIMENT_LOG.md](../EXPERIMENT_LOG.md) EXP-C-1 / EXP-H-1.

| Variant (all 70 questions) | recall@1 | MRR | NDCG@10 | Rerank ms p50 |
|---|---|---|---|---|
| hybrid, no reranking | 0.350 | 0.629 | 0.657 | — |
| **int8 MiniLM-L-6, 10 candidates** (chosen) | 0.398 | 0.674 | 0.696 | 378 |
| int8 MiniLM-L-6, 20 candidates | 0.398 | 0.677 | 0.702 | 673 |
| MiniLM-L-12, 20 candidates (best quality) | 0.433 | 0.698 | 0.724 | 2223 |
| int8 MiniLM-L-12, 10 candidates | 0.426 | 0.681 | 0.705 | 760 |
| jina-reranker-v1-tiny, 10 candidates | 0.419 | 0.678 | 0.695 | 550 |
| bge-reranker-base, 20 candidates | 0.374 | 0.669 | 0.676 | 7006 |

End to end (live server): paraphrased MRR 0.594 → 0.629, recall@5 0.652 → 0.711; keywords
MRR 0.690 → 0.736, recall@5 0.847 → 0.920; 389 ms p50 against 31 ms for hybrid alone.

**Decisions:** int8 MiniLM-L-6 over 10 candidates; reranking only in `POST /search/retrieve`
(the step before answers), so interactive search stays fast.

## Security review

| Area | Status |
|---|---|
| Authentication and permissions | required; candidates come from the permission-filtered hybrid search, so the reranker never sees another user's text |
| Validation | candidates 1–50, on/off; no model choice per request (unknown field → 422) |
| Supply chain | models only from Hugging Face organisations Xenova, jinaai and BAAI via fastembed; licences Apache-2.0 / MIT; a CC BY-NC model left out; files in the ignored `backend/.models/` |
| Failure | broken model → 503 with the fixed message; never an unreranked list labelled as reranked |
| Privacy | question and chunk texts never logged |
| Resource limits | ≤ 50 candidates, input ≤ 512 tokens, model in a worker thread; ~35 ms per candidate here (KI-054) |
| Secrets | none added; secret scan before each commit |

## Performance review

A cross-encoder pass costs about 35 ms per candidate on this laptop: reranking 10 candidates
is 0.37 s of the 0.39 s retrieval step. The int8 file halves the time with no quality loss for
MiniLM-L-6; larger models were 3–20× slower without being better here. Batch size made no
difference; a 256-token limit saved 5–10%.

## Documentation

Updated: API_DOCUMENTATION (`POST /search/retrieve` with a real response),
BACKEND_ARCHITECTURE (modules, flow, settings, tree), TECHNICAL_DECISIONS (TD-082),
EXPERIMENT_LOG (EXP-C-1 / EXP-H-1, planned table), KNOWN_ISSUES (KI-054 to KI-056), SECURITY,
PERFORMANCE_REPORT, TESTING_REPORT, DATABASE_SCHEMA (no migration), BACKEND_ROADMAP (Phase 11
delivered, Phase 12 preview), CHANGELOG, README, PROJECT_STATUS, this report.

## Problems met and how they were solved

- **Reranking was ten times slower than expected** (650 ms for 10 candidates with the
  smallest model). Profiling showed nothing misconfigured: this CPU needs about 110 ms per
  pair on one thread, 36 ms on all, matching the Phase 7 embedding speed. The int8 ONNX files
  (registered with `add_custom_model`) halved it; fewer candidates (10) halved it again.
- **The largest models would have taken hours.** Latency was timed on every third question
  only, and the last model (bge-reranker-v2-m3 int8) was stopped once bge-reranker-base had
  shown 4–7 s per question; no result is recorded for it.
- **Tests must not download models.** A word-overlap stand-in reranker is chosen in both test
  configurations; one optional test uses the real model only when it is already downloaded.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Answers with an LLM, context budgets (Experiment I) | Phase 12 (needs the user's provider choice and API key) |
| Reranker score thresholds for abstention | Phase 13 (KI-056) |
| Reranking latency on production hardware and under load | Phases 16, 20 (KI-054) |
| Unused experiment models (~2.5 GB) in `backend/.models/` | The user's clean-up (KI-055) |
| Delete `D:\p7-sandbox` and `D:\p7-onnx` | The user's clean-up (KI-045) |
| Delete the old `C:\dev\knowrix` copy and `C:\dev\rag-platform` | Clean-up, Open (KI-006, TD-069) |

## Lessons learned

- **Score once, rerank many ways.** A cross-encoder scores pairs independently, so each
  candidate was scored once per model and every depth was evaluated by sorting, instead of
  reranking four times.
- **Bigger models are not automatically better.** On this corpus the 22-million-parameter
  MiniLM beat the 278-million-parameter bge-reranker-base.
- **Measure the hardware before blaming the code.** The "slow" reranker matched the CPU's
  measured speed; the fixes were quantization and fewer candidates, not code changes.

## Next

Phase 12 (Context Assembly and LLM Integration): build context selection, prompts, the
provider abstraction, streaming, token and cost tracking with a stand-in provider, and ask
the user to choose the LLM provider and create an API key for the real model.
