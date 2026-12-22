# Backend Phase 13 Report: Citation and Abstention Engine

- **Date:** 2026-12-22
- **Status:** Complete with the stand-in model. How well the real model recognises unanswerable
  questions is measured once the user's API key exists (KNOWN_ISSUES KI-057).
- **Commits:** `e90a2cf` (code), documentation commit to follow

## Objective

Improve answer reliability (master instruction): abstain when the retrieved evidence is
insufficient, using measurable evidence and not the model's own confidence.

## Delivered

| Requirement | Evidence |
|---|---|
| Citation mapping and validation | Phase 12's re-verified citations; new: an answer with no valid citation is withheld |
| Source passage references | `citations[].passage`: the sentence around each quote, kept after the document is deleted |
| Evidence sufficiency checks | `assess_evidence`: the reranker's best score against cut-offs measured per model |
| Abstention logic | `abstention.py`: six reasons, before and after the model; each is returned with the answer |
| Unanswerable queries | the model is not asked when the score is too low, or when it is weak and a word of the question is in none of the user's documents |
| Conflicting evidence | `find_conflicts`: different amounts of the same unit, or a negation, in similar sentences of two documents; the newer one is named |
| Outdated information | newest version only (Phase 8); new: upload dates for the model and the user, `stale` sources, `superseded` / `deleted` citations in saved answers |
| Measurable criteria | EXP-J-1 on 100 questions, with a held-out check |
| Tests | 31 new (23 unit, 8 end-to-end); 373 in total |

## Results (EXP-J-1)

| | On the questions used to choose | On held-out questions |
|---|---|---|
| Unanswerable questions stopped | 26 of 30 (87%) | 83% |
| Answerable questions wrongly stopped | 3 of 67 (4%) | 6% |

The held-out column is what to expect on new questions about similar documents. The conflict
check flags 7 of 67 answers on the project's documents (nearly all false alarms) and found 8 of
12 hand-written contradictions.

## Verification (2026-12-22)

| Check | Result |
|---|---|
| Full test suite | **373 passed**, 0 failed, 0 skipped (125 against PostgreSQL) |
| Ruff, migration | clean; upgrade, downgrade, upgrade on a temporary database |
| 100 questions through `POST /chat` | the same outcomes as the experiment |
| Live check | contradiction reported, off-topic questions withheld at no cost, false citation withheld, no question words in the log |

## Problems met and how they were solved

- **The first conflict check was useless:** it flagged 48 of 67 answers, because decision numbers,
  versions and phase numbers differ between similar sentences. Only amounts with a unit are
  compared now.
- **The first figures were flattering:** the cut-offs were scored on the questions they were
  chosen on. A held-out check was added and its figures are the ones quoted.
- **The database was not running** during one test run, so 125 tests were skipped. That run was
  not counted.
- **A quote that ends its sentence pulled in the next one.** Found in the live check, fixed with a
  test.

## Incomplete or deferred work

| Item | Status |
|---|---|
| Real answers to the unanswerable questions that pass the check | Waiting for the API key (KI-057) |
| Cut-offs on other documents and more questions | Phase 14 (KI-062) |
| Conflicts in other units, opposites, names | Accepted (KI-063) |
| Languages other than English | Open (KI-065) |

## Next

Phase 14 (Evaluation Backend): versioned datasets, stored evaluation runs, comparisons, and
retrieval and generation metrics.
