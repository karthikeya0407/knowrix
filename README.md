# Knowrix

**Knowrix** is a production-oriented **Retrieval-Augmented Generation (RAG)** system: upload documents, ask
questions, and get answers that are grounded in those documents, with citations, and an honest
"I can't answer this reliably" when the evidence isn't there.

> **Status:** Backend Phase 1 (Architecture and Foundation) is complete: a tested FastAPI
> foundation with health endpoints. No RAG features yet. See
> [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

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
| [BACKEND_ROADMAP](docs/BACKEND_ROADMAP.md) | The 20 backend phases and their status |
| [ROADMAP](docs/ROADMAP.md) | Overall project phases and experiments |
| [BACKEND_ARCHITECTURE](docs/BACKEND_ARCHITECTURE.md) | Backend design as built |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Target system design |
| [API_DOCUMENTATION](docs/API_DOCUMENTATION.md) | Endpoints and the error format |
| [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md) | Database design |
| [SECURITY](docs/SECURITY.md) | Security controls, in place and planned |
| [TECHNICAL_DECISIONS](docs/TECHNICAL_DECISIONS.md) | Decisions and the reasons behind them |
| [TESTING_REPORT](docs/TESTING_REPORT.md) | Test results per phase |
| [PERFORMANCE_REPORT](docs/PERFORMANCE_REPORT.md) | Measured performance results |
| [CHANGELOG](docs/CHANGELOG.md) | History of changes |
| [KNOWN_ISSUES](docs/KNOWN_ISSUES.md) | Bugs, risks and technical debt |
| [EXPERIMENT_LOG](docs/EXPERIMENT_LOG.md) | Experiments A–J and their results |
| [EVALUATION_REPORT](docs/EVALUATION_REPORT.md) | Benchmark and evaluation results |

## Getting started (backend)

Requirements: [uv](https://docs.astral.sh/uv/) and Python 3.12. Commands below are PowerShell.

```powershell
cd backend
Copy-Item .env.example .env       # then adjust values if needed
uv sync                           # install dependencies from uv.lock
uv run python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API docs.

Run the tests and checks:

```powershell
uv run python -m pytest -v
uv run ruff check .
```
