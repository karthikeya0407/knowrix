# Architecture

_Version 0.1 (Phase 0): target architecture overview of the whole system. The backend as
built is described in [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md); phase numbers below
refer to the original [ROADMAP.md](ROADMAP.md), and the backend phases are in
[BACKEND_ROADMAP.md](BACKEND_ROADMAP.md)._

## Overview

The system has two main paths that are deliberately kept separate:

- **Ingestion (write path):** slow, runs in the background, once per document.
- **Query (read path):** latency-sensitive, runs on every question while the user waits.

```
                    ┌────────────────────────────────────┐
                    │  Frontend: React + TypeScript +    │
                    │  Tailwind (chat, docs, eval views) │
                    └─────────────────┬──────────────────┘
                                      │ HTTPS: REST + streaming (SSE)
                    ┌─────────────────▼──────────────────┐
                    │  FastAPI backend                   │
                    │  auth · validation · rate limiting │
                    └───────┬──────────────────┬─────────┘
          upload (async)    │                  │  question (sync, streamed)
   ┌────────────────────────▼───┐   ┌──────────▼───────────────────────────────┐
   │ INGESTION (Celery workers) │   │ QUERY PIPELINE                           │
   │ validate → parse → clean → │   │ 1. embed query                           │
   │ dedupe → chunk → embed →   │   │ 2. dense search ∥ sparse search          │
   │ store                      │   │ 3. Reciprocal Rank Fusion                │
   └──────────┬─────────────────┘   │ 4. cross-encoder rerank                  │
              │                     │ 5. context assembly (token budget)       │
              │                     │ 6. LLM answer + citations / abstain      │
              │                     └──────┬──────────────────────┬────────────┘
   ┌──────────▼─────────────────────────────▼──┐        ┌──────────▼──────────┐
   │ PostgreSQL                                │        │ Hosted LLM API      │
   │  · relational data (users, docs, jobs)    │        │ (behind a provider- │
   │  · pgvector (embeddings)                  │        │  independent layer) │
   │  · full-text search (tsvector)            │        └─────────────────────┘
   └───────────────────────────────────────────┘
   Redis: Celery job queue + cache
   OpenTelemetry → metrics + traces → Prometheus / Grafana (+ a trace store)

   OFFLINE evaluation pipeline:
   golden dataset (versioned) → run pipeline configurations → metrics → reports → CI gate
```

## Components

| Component | Responsibility | Phase |
|---|---|---|
| API layer (FastAPI) | HTTP endpoints, validation, auth, streaming responses | 1, 10, 16 |
| Ingestion | Upload validation, file type detection, parsing, cleaning, dedup, versioning | 2 |
| Chunking | Splitting documents into retrievable units, preserving metadata | 3 |
| Embeddings | Converting text to vectors (Sentence Transformers) | 4 |
| Dense retrieval | Vector similarity search in pgvector | 5 |
| Sparse retrieval | Keyword search (BM25-style / PostgreSQL full-text search) | 6 |
| Hybrid fusion | Reciprocal Rank Fusion of dense and sparse rankings | 7 |
| Reranker | Cross-encoder rescoring of top candidates | 8 |
| Context assembly | Selecting, ordering and budgeting context; citation mapping | 9 |
| Generation | Provider-independent LLM client, prompts, abstention | 10 |
| Evaluation | Golden dataset, retrieval and generation metrics, reports | 11 |
| Workers | Background ingestion and embedding jobs (Celery + Redis) | 15 |
| Observability | Tracing, metrics, dashboards | 13 |
| Frontend | User interface | 17 |

## Data storage (planned)

| Table | Holds |
|---|---|
| `users` | Accounts and roles |
| `documents` | One row per uploaded document |
| `document_versions` | Versions of a document, identified by content hash |
| `chunks` | Chunk text, metadata, embedding vector, full-text search vector |
| `ingestion_jobs` | Background job status |
| `query_logs` | Questions, retrieval results, latency, token usage |
| `eval_runs` | Evaluation runs and their metrics |

The schema is designed in Phases 1–4 and changed only through Alembic migrations.

## Planned repository layout

```
knowrix/
├── backend/
│   ├── app/
│   │   ├── api/            # HTTP routes
│   │   ├── core/           # config, logging, security, errors
│   │   ├── db/             # models, sessions
│   │   ├── ingestion/      # validation, parsers, cleaning, dedup
│   │   ├── chunking/       # chunking strategies
│   │   ├── embeddings/     # embedding model wrappers
│   │   ├── retrieval/      # dense, sparse, hybrid, reranker
│   │   ├── generation/     # context assembly, prompts, LLM providers
│   │   ├── evaluation/     # metric implementations
│   │   ├── workers/        # Celery tasks
│   │   └── main.py
│   ├── alembic/            # database migrations
│   ├── tests/              # unit/, integration/
│   └── pyproject.toml
├── frontend/
├── evaluation/             # datasets/, scripts/, reports/
├── experiments/
├── infra/                  # prometheus/, grafana/, otel/
├── docs/
├── .github/workflows/
├── docker-compose.yml
├── .env.example
└── README.md
```

## Key architectural principles

1. **One database** for relational data, vectors and keyword search, so permission filters run
   inside the same SQL query as retrieval.
2. **Access control inside retrieval**, never as a post-filter on results.
3. **Provider-independent LLM layer**, so the LLM vendor can be replaced.
4. **Embeddings tagged with model version**, because changing the model invalidates stored vectors.
5. **Infrastructure in Docker**: PostgreSQL, Redis, Celery workers and monitoring run in
   containers, not natively on Windows.
6. **Every component justified by measurement** against the golden evaluation dataset.
