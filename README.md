# Knowrix

**Knowrix** is a production-oriented **Retrieval-Augmented Generation (RAG)** system: upload documents, ask
questions, and get answers that are grounded in those documents, with citations, and an honest
"I can't answer this reliably" when the evidence isn't there.

> **Status:** Phase 0 (Engineering Foundations & Environment Setup) is in progress.
> No application code exists yet. See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## What it will do

- Ingest PDF, DOCX, TXT, Markdown and HTML documents (parsing, cleaning, deduplication, versioning)
- Split documents into chunks with configurable, experimentally compared strategies
- **Hybrid retrieval**: dense semantic search (pgvector) + sparse keyword search, fused with
  Reciprocal Rank Fusion
- **Cross-encoder reranking** of retrieved candidates
- Grounded answer generation through a provider-independent LLM layer, with source citations
  and abstention on insufficient evidence
- A versioned golden evaluation dataset with retrieval and generation metrics
- Observability (OpenTelemetry, Prometheus, Grafana), caching, background jobs, auth, CI/CD

Every major component is justified by a measured experiment. See
[docs/EXPERIMENT_LOG.md](docs/EXPERIMENT_LOG.md).

## Tech stack (planned)

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Data | PostgreSQL, pgvector, PostgreSQL full-text search, Redis |
| AI | Sentence Transformers (embeddings, cross-encoder), hosted LLM API |
| Jobs | Celery |
| Frontend | React, TypeScript, Tailwind CSS |
| Observability | OpenTelemetry, Prometheus, Grafana |
| Tooling | uv, Ruff, Pytest, Docker Compose, GitHub Actions |

## Documentation

| Document | Purpose |
|---|---|
| [PROJECT_STATUS](docs/PROJECT_STATUS.md) | Current phase, completed and pending work |
| [ROADMAP](docs/ROADMAP.md) | All phases and their deliverables |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | System design |
| [TECHNICAL_DECISIONS](docs/TECHNICAL_DECISIONS.md) | Decisions and the reasons behind them |
| [CHANGELOG](docs/CHANGELOG.md) | History of changes |
| [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) | Bugs, risks and technical debt |
| [EXPERIMENT_LOG](docs/EXPERIMENT_LOG.md) | Experiments A–J and their results |
| [EVALUATION_REPORT](docs/EVALUATION_REPORT.md) | Benchmark and evaluation results |

## Getting started

Setup instructions will be added in Phase 1, when the application skeleton exists.
