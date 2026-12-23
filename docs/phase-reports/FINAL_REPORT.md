# Final Phase Report: Benchmarking and Documentation

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Roadmap:** ROADMAP Phase 20, "Final Benchmarking & Documentation: engineering report and
  portfolio-ready repository"

## What was done

| Piece | Where | Result |
|---|---|---|
| Final benchmark | EXPERIMENT_LOG EXP-L-2, PERFORMANCE_REPORT | The production stack under load through the web server: searches 25 to 32 ms, reranked 328 ms, about 3 new reranked questions a second (CPU-bound), repeats 12 to 48 ms, zero errors; resources per container |
| Quality figures | EXP-K-1, re-checked by the CI evaluation gate on the last pull request | Hybrid + reranking: recall@5 0.786, recall@10 0.888, MRR 0.667; abstention 83% / 6% held-out |
| Engineering report | [ENGINEERING_REPORT.md](../ENGINEERING_REPORT.md) | The problem, the architecture, how every stage was decided, the results, the engineering practice, what went wrong and what it taught, limitations, next steps, the numbers |
| Screenshots | `docs/images/` (6), `frontend/scripts/screenshots.spec.ts` | Taken by Playwright from the production stack with realistic documents |
| README | `README.md` | Rewritten for readers new to the project: what it does, screenshots, results, how it is built, how to run it (production and development), documentation index |

## Honest notes

- The first benchmark run's "4 users cold" rows were in fact served from the cache (the run
  before had asked the same questions); they were measured again cold after clearing the cache,
  and only the cold figures are reported as cold.
- The Ask screenshot shows a "not found" answer: without an API key the production stack has no
  model, and a staged answer would misrepresent the product. Answers with citations are shown by
  the example on the home page, labelled as an example.
- Real-model answer quality remains unmeasured; the report says so in its summary.

## The project, complete

Twenty backend phases, six frontend phases and this one. What is left belongs to the owner: the
API key with a budget, to measure real answers, and optionally a server.
