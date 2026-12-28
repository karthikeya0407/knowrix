# Frontend Phase 5 Report: Evaluation and administration

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Plan:** [FRONTEND_ROADMAP.md](../FRONTEND_ROADMAP.md)

## Goal

Pages for administrators: measure Knowrix on question sets with known answers, compare runs to
tell real improvements from noise, and keep an eye on the background workers.

## What was built

| Piece | Where | What it does |
|---|---|---|
| Access | `src/admin/AdminOnly.tsx`, `AppShell.tsx` | Evaluation and Operations appear in the rail for administrators only; anyone else opening them gets an explanation (the API refuses them anyway) |
| Metric names | `src/admin/metrics.ts` | Every metric in plain words ("Evidence found in the top 5", "Right decision to answer or not") with its technical name beside it; a stable order (retrieval, then answers) |
| Evaluation | `src/routes/Evaluation.tsx` | Runs with status, progress while running, and a headline result; two finished runs chosen and compared (the older is the baseline); starting a run (question set, evidence or answers, search method, label; for answers, grading by a second model and a spending limit, with a note on cost); question sets listed and added from a JSON file |
| A run | `src/routes/RunPage.tsx` | Progress, cost and time per question; all scores; how many unanswerable questions were declined and answerable ones wrongly declined; every question with its scores and outcome, 25 per page |
| Comparison | `src/routes/ComparePage.tsx` | Before, after, the change with its 95% interval, how many questions got better, stayed the same or got worse, and the verdict in words ("Better", "Worse", "No clear change", "Too few questions to tell"); the settings that differ; warnings |
| Operations | `src/routes/Operations.tsx` | Workers (queues, work in progress, jobs done), job counts by type and state, messages waiting, jobs that failed for good with the reason and "Retry", cache figures, rate limits and database connections; refreshed every 5 seconds |

## Results

| Check | Result |
|---|---|
| Frontend tests | **51 passed** (7 new) |
| ESLint, types, build | clean |
| Browser, real API, administrator | the six EXP-K-1 runs; the comparison reproduces Phase 14's finding (reranking improves evidence in the top 3, nothing else clearly); a run's page; the operations page |

Found and fixed in the browser check: job counts showed "[object Object]" and cache figures were
missing (both nested deeper than assumed). No new run was started in the development database,
to keep its benchmark history as it is; starting runs is covered by tests.

## Next

Frontend Phase 6: production (the app served with the API in the production stack, a content
security policy, browser tests, an accessibility review).
