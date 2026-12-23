# Roadmap

Development proceeds phase by phase. A phase is complete only after its tests pass, its
documentation is updated, a completion report is written, and the phase gate is approved.

> **Note (2026-11-30):** After Phase 0, development switched to the backend-first track in
> [BACKEND_ROADMAP.md](BACKEND_ROADMAP.md) (TECHNICAL_DECISIONS TD-013). This roadmap remains
> the overall plan; its backend phases are covered by the backend roadmap, and the frontend
> (Phase 17 here) follows afterwards.

| # | Phase | Deliverable | Status |
|---|---|---|---|
| 0 | Engineering Foundations & Environment Setup | Configured environment, architecture overview | Complete |
| 1 | System Architecture & Project Foundation | Running application skeleton (FastAPI, config, logging, Docker Compose) | Not started |
| 2 | Document Ingestion & Parsing | Reliable ingestion of PDF, DOCX, TXT, Markdown, HTML | Not started |
| 3 | Intelligent Chunking | Configurable chunking engine backed by experiments | Not started |
| 4 | Embeddings & Vector Storage | Persistent vector index (PostgreSQL + pgvector) | Not started |
| 5 | Dense Retrieval | Measurable semantic search (Recall@K, Precision@K, MRR, NDCG@K) | Not started |
| 6 | Sparse Retrieval & BM25 | Working lexical retrieval engine | Not started |
| 7 | Hybrid Search & Reciprocal Rank Fusion | Benchmarked hybrid retrieval | Not started |
| 8 | Cross-Encoder Reranking | Reranking with measured quality and latency impact | Not started |
| 9 | Context Assembly & Prompt Engineering | Token-budgeted, citation-mapped context | Not started |
| 10 | LLM Integration & Answer Generation | Grounded, cited, streaming answers with abstention | Not started |
| 11 | RAG Evaluation Framework | Golden dataset + reproducible evaluation reports | Not started |
| 12 | Failure Analysis & Reliability | Failure analysis and reliability report | Not started |
| 13 | Observability & Distributed Tracing | End-to-end tracing and metrics | Not started |
| 14 | Performance Optimization | Before/after performance report | Not started |
| 15 | Background Processing & Scalability | Celery-based ingestion and job tracking | Complete (backend Phase 15, 2026-12-22) |
| 16 | Security & Access Control | Auth, roles, cross-user isolation tests | Partly: auth and roles (backend Phase 3), limits (backend Phase 16); isolation tests in backend Phase 18 |
| 17 | Frontend | React + TypeScript + Tailwind application | Complete (2026-12-23, frontend phases F1 to F6, see [FRONTEND_ROADMAP.md](FRONTEND_ROADMAP.md)) |
| 18 | Automated Testing & CI/CD | GitHub Actions with evaluation gates | Complete (backend Phase 19, browser tests in Frontend Phase 6) |
| 19 | Production Deployment | Deployed, monitored application | Ready to deploy (backend Phase 20, Frontend Phase 6); not hosted yet (the user's choice) |
| 20 | Final Benchmarking & Documentation | Engineering report and portfolio-ready repository | Complete (2026-12-23): [ENGINEERING_REPORT.md](ENGINEERING_REPORT.md) |

## Required experiments

| ID | Comparison | Planned phase |
|---|---|---|
| A | Dense vs sparse retrieval | 6 |
| B | Dense-only vs hybrid retrieval | 7 |
| C | Hybrid vs hybrid + reranking | 8 |
| D | Chunking strategies | 3 (revisited after 5) |
| E | Embedding models | 4–5 |
| F | Top-K values | 5–7 |
| G | RRF parameters | 7 |
| H | Reranking candidate sizes | 8 |
| I | Context token budgets | 9–10 |
| J | Abstention enabled vs disabled | 10–12 |

Results are recorded in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md). No result is reported unless it
was actually measured.
