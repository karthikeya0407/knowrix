# Backend Phase 14 Report: Evaluation Backend

- **Date:** 2026-12-22
- **Status:** Complete. The judged metrics (faithfulness, answer relevance, citation support)
  are built and tested with stand-ins; real scores wait for the user's API key (KNOWN_ISSUES
  KI-066).
- **Commits:** `860c5d1` (code), documentation commit to follow

## Objective

Build an independent RAG evaluation framework (master instruction): golden datasets, dataset
versioning, evaluation execution, result storage, benchmark comparisons, retrieval and
generation evaluation, reproducible.

## Delivered

| Requirement | Evidence |
|---|---|
| Golden datasets | `POST /evaluation/datasets`; the three question sets merged as `knowrix-docs-golden` v1 (100 questions) |
| Dataset versioning | frozen versions numbered per name, identified by a SHA-256 of their questions; the same questions are never stored twice |
| Evaluation execution | `POST /evaluation/run`: retrieval runs (four retrievers) or answer runs through `AnswerEngine`, the code of `POST /chat`; background, one at a time, spending limit |
| Result storage | `evaluation_results`: each question's metrics and details; runs keep settings, models, prompt and judge versions, commit, documents |
| Benchmark comparisons | `GET /evaluation/compare`: paired bootstrap, 95% interval, verdict, changed settings, warnings |
| Retrieval metrics | Recall@5, Recall@10, Precision@K, MRR, NDCG@K (and @1, @3) |
| Generation metrics | context precision and recall, citation validity, correctness and coverage, abstention accuracy (no model); faithfulness, answer relevance, citation support (Claude judge) |
| Ragas | its definitions, implemented without the library (57 more packages, LangChain and OpenAI defaults, reference answers it would need; TD-085) |
| Reproducible | dataset hash, corpus fingerprint, every setting and version stored; `experiments/evaluation_benchmark.py` |
| Tests | 32 new (21 unit, 11 end-to-end); 405 in total |

Also: `GET /evaluation/runs/{id}/results`; the management command `python -m app.admin`
(KI-016, the first administrator feature).

## Results (EXP-K-1)

| Retriever | Recall@5 | Recall@10 | MRR | NDCG@10 |
|---|---|---|---|---|
| dense | 0.605 | 0.800 | 0.571 | 0.585 |
| sparse | 0.686 | 0.779 | 0.586 | 0.607 |
| hybrid | 0.721 | 0.888 | 0.629 | 0.657 |
| hybrid + reranking | **0.786** | **0.888** | **0.667** | **0.689** |

The backend reproduces Experiments B, C and J through its API (abstention: 26 of 30
unanswerable and 5 of 70 answerable questions withheld). New: reranking's MRR gain (+0.04) is
within the noise of 70 questions (95% interval −0.02 to +0.10); its top-3 gain is clear
(recall@3 +0.10, +0.01 to +0.19).

## Verification (2026-12-22)

| Check | Result |
|---|---|
| Full test suite | **405 passed**, 0 failed, 0 skipped (136 against PostgreSQL) |
| Ruff, migration | clean; upgrade, downgrade, upgrade on a temporary database; `alembic check` clean |
| Live API (EXP-K-1) | 6 runs, 600 results stored; no question words, warnings or errors in the log |
| Refactor safety | the chat and abstention tests passed unchanged after `AnswerEngine` was extracted |

## Problems met and how they were solved

- **The spending limit was not a limit:** four questions started at once before any cost was
  known. The first question now runs alone; later ones start only while the average says they
  fit.
- **A keyword-only run was marked simulated** because of a stand-in embedder it never uses.
- **Two test files had the same name** in different folders; pytest refused to collect them.
- **The runs name the previous commit:** they ran before the code was committed (KI-069).

## Incomplete or deferred work

| Item | Status |
|---|---|
| Judged metrics on real answers, judging cost | Waiting for the API key (KI-066) |
| More questions, by another author | Open (KI-070) |
| Runs outside the API process | Phase 15 (KI-068) |

## Next

Phase 15 (Background Processing and Job Management): Redis, Celery, jobs with retries and
status, idempotent processing.
