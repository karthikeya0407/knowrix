# Backend Phase 19 Report: API Testing and Automated Quality Gates

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Decision:** [TECHNICAL_DECISIONS TD-091](../TECHNICAL_DECISIONS.md)
- **Pull request:** [karthikeya0407/knowrix#1](https://github.com/karthikeya0407/knowrix/pull/1)

## Goal (master instruction)

Automated tests that must pass before merging: unit, integration, API, database, retrieval,
authentication, security, regression and end-to-end tests, in GitHub Actions; evaluation
regression tests when retrieval or generation changes.

## What was built

| Piece | Where | What it does |
|---|---|---|
| CI workflow | `.github/workflows/ci.yml` | On every push to `main`, every pull request and weekly: Ruff lint (with security rules) and format, unit tests, integration tests against a pgvector service in two parallel groups, combined coverage ≥ 88%, `pip-audit` on every locked package |
| Evaluation gate | `.github/workflows/evaluation.yml`, `backend/experiments/evaluation_gate.py`, `backend/evaluation/baselines/gate.json` | When retrieval, generation, chunking, embeddings, ingestion, their settings, the datasets or the lock file change: measures the 100-question golden dataset with the real models in a temporary database and compares each question with the committed baseline; fails on a clear drop of at least 0.02 in a key metric |
| API contract | `backend/tests/test_api_contract.py`, `backend/tests/contract/openapi.json` | The OpenAPI schema must equal the committed snapshot; breaking changes are named; every route documents its errors and needs a login unless public |
| End-to-end test | `backend/tests/integration/test_end_to_end.py` | One user's whole journey through the API, from registration to logout |
| CI-friendly tests | `backend/tests/integration/conftest.py` | `KNOWRIX_REQUIRE_DATABASE=1` turns "database unreachable, skip" into a failure |
| Coverage | `pytest-cov` (development dependency) | Coverage per job, combined in CI |

## Results

### On GitHub (pull request #1, commit c8a10f5)

| Job | Result | Time |
|---|---|---|
| Lint and format | ✅ | 10 s |
| Unit tests | ✅ | 29 s |
| Integration tests (1) | ✅ | 1 min 36 s |
| Integration tests (2) | ✅ | 1 min 26 s |
| Coverage | ✅ **91%** (7,345 statements, 667 not run) | 11 s |
| Dependency audit | ✅ | 20 s |
| Evaluation gate | ✅ the same figures as the Windows baseline, all 13 metrics | 2 min 3 s |

The whole CI run takes about 2 minutes. The first run (commit 2088cd5) failed in the unit job:
`app.main` builds the app on import and needs `KNOWRIX_JWT_SECRET_KEY`, which locally comes from
`backend/.env`. The unit job now generates its own masked secret, like the integration jobs.
That failure is the gate doing its job: a setup that only worked on the developer's laptop.

### Locally

- **476 passed**, 0 failed, 0 skipped (298 unit, 178 integration); Ruff and format clean.
- Evaluation gate: the baseline is the same as EXP-K-1 (reranked recall@5 0.786, recall@10
  0.888, MRR 0.667; abstention accuracy 0.91); a check against it passes in 106 s.
- **The gate catches a real regression:** with reranking switched off it fails, on recall@3
  0.681 → 0.598 (−0.083, 95% interval −0.169 to −0.000). Smaller drops on other metrics stay
  "no clear change", as they should on 70 answerable questions.

## Security

- No repository secrets are needed. Each job generates a random token-signing secret and masks
  it in the logs; the service database's password is a literal that exists only for one job.
- Workflows run with read-only repository access (`permissions: contents: read`).
- `pip-audit` runs on every pull request and weekly; the one ignored advisory (Pillow
  CVE-2026-137940) cannot be reached here (KI-084).
- The secret scan before each commit found nothing.

## Branch protection (enabled 2026-12-23, with the user's approval)

`main` now requires six checks before anything is merged: Lint and format, Unit tests,
Integration tests (1), Integration tests (2), Coverage, Dependency audit. The rule applies to
administrators too, forbids force pushes and deleting `main`, and requires review conversations
to be resolved. Direct pushes to `main` are refused, so every change goes through a pull request
(this one included). The evaluation gate stays optional: it runs only for some changes, and a
required check that never starts would block other pull requests.

## Not done (waiting for the user)

- Real-model answer quality (KI-057) still needs the Anthropic API key; the gate uses the
  stand-in answer model, so it guards retrieval, context and abstention, not answer wording.

## Next

Backend Phase 20: Production Deployment and Final Audit.
