# Backend Architecture

_Version 13.0, Backend Phase 13 (2026-12-22). The system-wide target design is in
[ARCHITECTURE.md](ARCHITECTURE.md); this document describes the backend as built._

## Layers

Code depends only on layers below it. API routes contain no business logic, and only
repositories talk to the database.

```
  HTTP request
      │
┌─────▼──────────────────────────────────────────────────────────────┐
│ Middleware      RequestContext → CORS → BodySizeLimit              │  app/core/middleware.py
├────────────────────────────────────────────────────────────────────┤
│ API             routers + endpoints, schemas, guards               │  app/api/, app/schemas/
├────────────────────────────────────────────────────────────────────┤
│ Services        business logic; commit units of work               │  app/services/
│                 (+ IngestionRunner, run after the response)        │
├────────────────────────────────────────────────────────────────────┤
│ Repositories    database queries; flush, never commit              │  app/repositories/
├────────────────────────────────────────────────────────────────────┤
│ Database        engine + pool, session per request, models         │  app/db/, app/models/
└────────────────────────────────────────────────────────────────────┘
        │
  PostgreSQL 18 + pgvector (Docker), schema managed by Alembic         backend/alembic/
  Uploaded files: FileStorage → local upload folder                    app/core/storage.py
  Text extraction: parsers and cleaning, no database access            app/ingestion/
  Cross-cutting: app/core/ (config, logging, errors, middleware, file checks, storage)
```

## Folder structure (as built)

```
backend/
├── app/
│   ├── main.py                     # create_app() factory, lifespan, middleware, storage, routers
│   ├── core/
│   │   ├── config.py               # Settings (Pydantic Settings, KNOWRIX_ prefix)
│   │   ├── logging_config.py       # JSON / console logging, request_id context variable
│   │   ├── exceptions.py           # AppError hierarchy (+ response headers) + exception handlers
│   │   ├── middleware.py           # request ID + access log; request size limit (plain ASGI)
│   │   ├── security.py             # Argon2id passwords, JWT access tokens, refresh-token hashes
│   │   ├── files.py                # upload checks: clean name, type by content, size, SHA-256
│   │   └── storage.py              # FileStorage Protocol (save, load, delete), LocalFileStorage
│   ├── api/
│   │   ├── dependencies.py         # SettingsDep (app's settings), EmbedderDep (app's model), CurrentUser, require_role(...)
│   │   └── v1/
│   │       ├── router.py           # combines every v1 endpoint group
│   │       └── endpoints/
│   │           ├── health.py       # /health, /health/ready
│   │           ├── auth.py         # /auth/register, /login, /refresh, /logout, /me
│   │           ├── documents.py    # /documents: upload, versions, list, get, status, process, content, chunks, chunks/preview, embeddings, delete
│   │           ├── search.py       # POST /search (dense or sparse), POST /search/hybrid, POST /search/retrieve
│   │           └── chat.py         # POST /chat (JSON or Server-Sent Events), GET /chat/conversations[/{id}[/messages]]
│   ├── schemas/
│   │   ├── health.py               # HealthResponse, CheckResult, ReadinessResponse
│   │   ├── auth.py                 # Register/Login/Refresh requests, TokenResponse, UserResponse
│   │   └── documents.py            # Document(Detail|List|Status|Content|Block|Chunks)Response, DocumentVersionResponse,
│   │                               # ChunkResponse, ChunkPreviewRequest / Response, ChunkMetricsResponse,
│   │                               # DocumentEmbeddingsResponse, EmbeddingModelResponse
│   │   ├── search.py               # SearchRequest (+ filters), SearchResultResponse, SearchResponse
│   │   ├── chat.py                 # ChatRequest, ChatResponse (segments, citations, sources, uncertainty, usage, cost), conversations
│   │   └── evaluation.py           # datasets, run requests and settings, runs, results, comparisons
│   ├── services/
│   │   ├── auth.py                 # AuthService: register, login, refresh, logout
│   │   ├── documents.py            # DocumentService: upload, add_version, get, status, process_again, get_content,
│   │   │                           # get_chunks, preview_chunks, get_embeddings, list, delete
│   │   ├── ingestion.py            # IngestionRunner (read, chunk) and EmbeddingRunner (vectors): claim, heartbeat, retry, dead letter
│   │   ├── jobs.py                 # JobService: list jobs, retry a failed one (administrators)
│   │   ├── search.py               # SearchService: visibility rule, filters, 503 on model failure, logs without the question
│   │   ├── answering.py            # AnswerEngine: retrieval, context, evidence, model, checked answer (shared by chat and evaluation)
│   │   ├── chat.py                 # ChatService: conversation and history, AnswerEngine, answer, stream (SSE), save
│   │   └── evaluation.py           # EvaluationService (datasets, start, runs, results, compare), EvaluationRunner, recover_interrupted_runs
│   ├── db/
│   │   ├── interface.py            # Database Protocol (ping, close, session_factory) + attach_database()
│   │   ├── postgres.py             # PostgresDatabase: async engine, pool, session factory
│   │   ├── app_role.py             # the least-privilege database role (rows only), run by `migrate`
│   │   └── session.py              # get_session / SessionDep: one session per request
│   ├── models/                     # 16 tables (see DATABASE_SCHEMA.md)
│   │   ├── base.py                 # Base, naming convention, ID and timestamp mixins, enum_type()
│   │   ├── users.py                # Role, User
│   │   ├── documents.py            # Document, DocumentVersion, ProcessingJob, DocumentBlock, Chunk, Embedding
│   │   ├── chat.py                 # Conversation, Message, Citation
│   │   ├── evaluation.py           # EvaluationDataset, EvaluationRun, EvaluationResult
│   │   ├── audit.py                # AuditEvent
│   │   ├── tokens.py               # RefreshToken
│   │   └── __init__.py             # imports every model so Base.metadata knows all tables
│   └── repositories/
│       ├── base.py                 # Repository[Model]: get, add, delete, flush; IntegrityError → 409
│       ├── users.py                # RoleRepository, UserRepository (get_by_email, get_with_role)
│       ├── tokens.py               # RefreshTokenRepository (locked lookup, revoke a family)
│       ├── audit.py                # AuditEventRepository.record (with target type and ID)
│       ├── documents.py            # Document (owner-limited), DocumentVersion, DocumentBlock, Chunk, ProcessingJob repositories
│       ├── embeddings.py           # EmbeddingRepository (store, counts per model, backfill queries, prune, nearest), nearest_query
│       ├── search_scope.py         # searchable() and filtered(): what a search may return (shared by dense and sparse)
│       ├── text_search.py          # TextSearchRepository: analyse a question, BM25 over the GIN matches (bm25_query)
│       ├── chat.py                 # Conversation (owner only), Message (recent exchanges), Citation repositories
│       └── evaluation.py           # datasets, runs (start lock), results, the corpus of a run
│   └── ingestion/                  # no database, no web framework: bytes in, blocks out
│       ├── results.py              # Block, ParsedDocument, IngestionError and its subclasses
│       ├── cleaning.py             # normalize_text, unwrap_lines, page numbers, repeated lines
│       ├── pdf.py                  # pdfplumber: lines, headings, tables, headers/footers removed
│       ├── word.py                 # python-docx, after the ZIP size check
│       ├── webpage.py              # Beautiful Soup (html.parser): visible text only
│       ├── plain_text.py           # TXT and Markdown
│       └── pipeline.py             # extract_document: pick the parser, positions, text hash, metadata
│   └── chunking/                   # no database, no web framework: blocks in, chunks out
│       ├── config.py               # ChunkingStrategy, ChunkingConfig, defaults and limits
│       ├── tokens.py               # TokenCounter Protocol, ApproximateTokenCounter ("approximate-v1")
│       ├── sentences.py            # split_sentences (rule-based, character positions)
│       ├── embeddings.py           # Embedder Protocol, HashingEmbedder (stand-in), cosine_similarity
│       ├── engine.py               # chunk_blocks: groups, units, topic changes, packing with overlap
│       └── metrics.py              # measure: sizes, sentence ends, split tables, mixed sections, overlap, coverage
│   └── embeddings/                 # embedding models and vector index helpers (no web framework)
│       ├── base.py                 # EmbeddingModel Protocol, EmbeddingSpec, EmbeddingError, ChunkingEmbedder adapter
│       ├── fastembed_model.py      # FastEmbedModel: ONNX model loaded on first use, revision as version, own tokenizer
│       ├── hashing.py              # HashingEmbeddingModel: stand-in for tests (no download)
│       ├── factory.py              # create_embedding_model(settings)
│       ├── validation.py           # validate_vectors (count, size, finite, non-zero, length 1), in_batches
│       ├── indexing.py             # per-model HNSW index name and SQL, vector_expression
│       └── backfill.py             # backfill(...) and the CLI: `uv run python -m app.embeddings.backfill [--prune]`
│   └── retrieval/                  # finding the chunks that answer a question (no web framework)
│       ├── base.py                 # SearchFilters, RetrievedChunk (shared by every retriever), RetrievalResult
│       ├── dense.py                # DenseRetriever: embed the question, nearest vectors, 0–1 scores, timings
│       ├── sparse.py               # SparseRetriever: question words and phrases, BM25 ranking, timings
│       ├── fusion.py               # RRF and weighted min-max fusion, duplicates merged (pure functions)
│       ├── hybrid.py               # HybridRetriever: both retrievers concurrently (two sessions), fused, sources
│       ├── rerank.py               # Reranker Protocol, CrossEncoderReranker (fastembed, int8 models registered), WordOverlapReranker (tests), create_reranker
│       ├── pipeline.py             # RerankedRetriever: hybrid candidates → reranker → top K (the retrieval step for answers)
│       ├── text_search.py          # the SQL functions that make text searchable; phrases; safe tsquery text
│       ├── metrics.py              # Precision@K, Recall@K, reciprocal rank, NDCG@K
│       └── evaluation.py           # question sets, evidence located in the text, relevance by overlap, scoring
│   └── generation/                 # answers from the retrieved chunks (no web framework, no database)
│       ├── context.py              # select_context: deduplicate, keep the reranker's order, token budget
│       ├── prompts.py              # SYSTEM_PROMPT (answer-v2), one citable document per chunk, build_messages
│       ├── providers.py            # LLMProvider: AnthropicProvider (SDK, streaming, fallback), FakeLLMProvider, errors
│       ├── answer.py               # check_answer: verify citations, segments, unsupported claims, status, passages
│       ├── evidence.py             # assess_evidence: reranker-score cut-offs, question words found
│       ├── abstention.py           # when to say "not found", before and after the model, with the reason
│       ├── conflicts.py            # find_conflicts: sources that may disagree (amounts, negation)
│       └── cost.py                 # answer_cost from KNOWRIX_LLM_PRICES
│   └── evaluation/                 # the evaluation framework (no web framework, no database)
│       ├── golden.py               # dataset items, content hash, merging question sets, file names
│       ├── metrics.py              # context precision / recall, citation metrics, the run summary
│       ├── judge.py                # Judge: AnthropicJudge (structured output, judge-v1), FakeJudge; faithfulness, citation support
│       └── compare.py              # paired bootstrap, verdicts, changed settings
│   ├── core/ratelimit.py           # RateLimiter (Redis or memory, fixed windows), limited(group, per)
│   ├── core/telemetry.py           # OpenTelemetry providers and exporters, Instruments, step() spans
│   ├── core/monitoring.py          # request/database/Celery instrumentation, GET /metrics, health monitor
│   ├── generation/instrumented.py  # InstrumentedProvider: GenAI spans and metrics; record_answer
│   ├── admin.py                    # management command: `uv run python -m app.admin grant|revoke <email>`
│   ├── worker.py                   # the Celery worker: `uv run python -m celery -A app.worker worker --pool threads`
│   ├── prefetch.py                 # downloads the models and checks their pinned checksums (image build)
│   ├── cache/                      # caching (Phase 16, TD-087)
│   │   ├── store.py                # Cache: RedisCache (breaker), MemoryCache, NullCache; store_later
│   │   ├── embeddings.py           # CachingEmbedder: question vectors by model version
│   │   ├── retrieval.py            # RetrievalCache: results by scope, settings and the documents' fingerprint
│   │   └── answers.py              # AnswerCache: complete answers by the whole model request
│   └── jobs/                       # background jobs (Phase 15, TD-086)
│       ├── dispatch.py             # JobKind, queues, InlineDispatcher, CeleryDispatcher (send, record dispatched_at)
│       ├── celery_app.py           # create_celery: Redis broker, late acknowledgement, prefetch 1, routes
│       ├── lifecycle.py            # retry waits, leases, heartbeat context
│       ├── runners.py              # JobRunners: ingestion, embedding and evaluation runners with shared models
│       ├── worker_runtime.py       # WorkerRuntime (event loop thread, database, models), register_tasks
│       ├── sweep.py                # abandoned and lost jobs sent again, dead evaluation runs closed
│       ├── cleanup.py              # hourly: expired refresh tokens, stored files no version uses
│       └── monitor.py              # workers (Celery inspect), queue lengths (Redis), job counts
├── alembic/
│   ├── env.py                      # URL from Settings, Base.metadata, selector loop on Windows; ignores ix_embeddings_hnsw_*
│   ├── script.py.mako              # template for new migrations
│   └── versions/                   # 5d4173b6cd21 (initial schema), 839f67df9b62 (refresh tokens, roles),
│                                   # 5ae1e4bc35c6 (document blocks), 72fe9ed984fc (embedding indexes),
│                                   # 1e74b5a864ca (chunk search vectors: functions, column, GIN index),
│                                   # 2b4cc2151ef0 (answer cost, cache tokens, metadata; citation positions),
│                                   # 9c12ae2e48ac (citation passages), 0049f1c5171d (evaluation results),
│                                   # da1f4036589e (job retries and heartbeats)
├── alembic.ini                     # Alembic settings (no database URL), Ruff post-write hooks
├── tests/
│   ├── conftest.py                 # settings, database (fake), app, client fixtures
│   ├── fakes.py                    # FakeDatabase
│   ├── pdf_factory.py              # builds small real PDFs in memory for tests
│   ├── test_health.py              # 7 tests
│   ├── test_errors.py              # 9 tests
│   ├── test_database_errors.py     # 2 tests
│   ├── test_security.py            # 12 tests
│   ├── test_files.py               # 23 tests
│   ├── test_storage.py             # 6 tests
│   ├── test_cleaning.py            # 19 tests
│   ├── test_parsers.py             # 29 tests
│   ├── test_chunking.py            # 44 tests
│   ├── test_embedding_engine.py    # 18 tests (one uses the real model if downloaded)
│   ├── test_retrieval.py           # 19 tests (one checks both question sets against the pinned docs)
│   ├── test_text_search.py         # 7 tests (one checks the migration's SQL)
│   ├── test_fusion.py              # 9 tests (fusion worked out by hand; hybrid request rules)
│   ├── test_rerank.py              # 8 tests (one uses the real reranker if downloaded)
│   ├── test_generation.py          # 13 tests (context, prompt, answer checking, cost, both providers)
│   ├── test_evidence.py            # 23 tests (evidence, abstention, conflicts, passages)
│   ├── test_evaluation_framework.py  # 21 tests (datasets, metrics, summary, comparison, judge, run settings)
│   ├── test_job_queue.py           # 10 tests (retry waits, leases, Redis address, Celery settings, dispatchers, heartbeats)
│   ├── test_cache.py               # 9 tests (stores, breaker, question vectors, results, answers, rate limits, hashing)
│   ├── test_telemetry.py           # 4 tests (step spans, GenAI span, trace IDs in logs, gauges)
│   ├── test_hardening.py           # 4 tests (streaming deadline, JSON-only jobs, database timeouts)
│   ├── test_production_settings.py # 20 tests (unsafe production settings refused, HSTS, database TLS)
│   ├── test_prefetch.py            # 3 tests (model files against pinned checksums)
│   ├── test_api_contract.py        # 2 tests (OpenAPI snapshot, logins and responses documented); contract/openapi.json
│   └── integration/                # need PostgreSQL; use the knowrix_test database
│       ├── conftest.py             # migrated_database, session, anyio_backend fixtures
│       ├── test_database.py        # 10 tests
│       ├── test_auth.py            # 15 tests
│       ├── test_documents.py       # 17 tests
│       ├── test_ingestion.py       # 18 tests
│       ├── test_chunks.py          # 11 tests
│       ├── test_embeddings.py      # 11 tests
│       ├── test_search.py          # 9 tests
│       ├── test_sparse_search.py   # 9 tests
│       ├── test_hybrid_search.py   # 5 tests
│       ├── test_retrieve.py        # 5 tests
│       ├── test_chat.py            # 7 tests
│       ├── test_abstention.py      # 8 tests
│       ├── test_evaluation.py      # 11 tests (datasets, runs, results, comparison, limits, access, roles)
│       ├── test_jobs.py            # 10 tests (two jobs, retries, dead letters, takeover, sweep, clean-up, admin, a real Celery worker)
│       ├── test_cache.py           # 7 tests (cached searches and answers, invalidation, no sharing, rate limits, stats)
│       ├── test_limits.py          # 2 tests (storage quota, daily spending limit)
│       ├── test_observability.py   # 5 tests (one trace per request, jobs in the upload trace, no private text, metrics, token)
│       ├── test_security_audit.py  # 9 tests (tokens, roles, other users' documents, injection, malformed input, uploads, limits, headers)
│       ├── test_reliability.py     # 9 tests (database and Redis down, model timeouts and hangs, concurrent processing, crash while saving, job time limit)
│       ├── test_end_to_end.py      # 1 test (one user's whole journey through the API)
│       └── test_app_role.py        # 9 tests (the app's database role: rows yes, schema no)
├── experiments/
│   ├── chunking_comparison.py      # Experiment D part 1: `uv run python -m experiments.chunking_comparison <folder>`
│   ├── embedding_comparison.py     # Experiment E part 1: `uv run python -m experiments.embedding_comparison <folder>`
│   ├── vector_index_benchmark.sql  # HNSW vs IVFFlat vs exact search (run with psql in knowrix_scratch)
│   ├── retrieval_evaluation.py     # Experiments E/D part 2 (memory); the search service, dense and sparse (service, EXP-A-2)
│   ├── sparse_variants.py          # Experiment A part 1: keyword-search designs in knowrix_scratch
│   ├── fusion_variants.py          # Experiments B / G: fusion variants on the live API's rankings
│   ├── rerank_variants.py          # Experiments C / H: rerankers and candidate counts on the same rankings
│   ├── abstention_thresholds.py    # Experiment J: evidence cut-offs and the conflict check
│   ├── evaluation_benchmark.py     # EXP-K-1: the whole benchmark through the evaluation API
│   ├── load_test.py                # EXP-L-1: latency, throughput, errors, CPU, memory, tokens, cost per query
│   ├── evaluation_gate.py          # CI evaluation gate: the golden dataset against evaluation/baselines/gate.json
│   └── query_plans.py              # EXPLAIN ANALYZE of the queries behind every search
├── evaluation/
│   └── datasets/                   # questions with evidence quotes in docs/ at f0aabfe
│       ├── knowrix_docs_v1.json    # 45 paraphrased questions
│       ├── knowrix_keywords_v1.json  # 25 keyword questions (names, codes, IDs, acronyms)
│       └── knowrix_unanswerable_v1.json  # 30 questions the documents do not answer
├── .env.example                    # documented configuration template (committed)
├── .env                            # local configuration (ignored by Git)
├── scripts/
│   └── set_anthropic_key.ps1       # saves KNOWRIX_ANTHROPIC_API_KEY in backend/.env from a hidden prompt
├── uploads/                        # uploaded files, created on the first upload (ignored by Git)
├── .models/                        # downloaded embedding models, created on first use (ignored by Git)
├── .python-version                 # 3.12
├── pyproject.toml                  # dependencies, pytest and Ruff settings
└── uv.lock                         # exact dependency versions

Repository root: .github/workflows (ci.yml, evaluation.yml), docker-compose.yml (development:
PostgreSQL, Redis; profile `observability`: Jaeger, Prometheus, Grafana), docker-compose.prod.yml
(production: PostgreSQL, Redis, migrate, api, worker; optional monitoring), deploy/ (make_env.py,
smoke_test.py, backup.sh, restore.sh), observability/ (Prometheus config and alert rules, Grafana
provisioning and dashboard, make_dashboard.py), .env.example, .env.production.example,
.env and .env.production (ignored). backend/Dockerfile and backend/.dockerignore: the production
image.
```

Every backend phase of the master instruction is built; deployment is described in DEPLOYMENT.md.

## Request lifecycle

1. **Uvicorn** receives the HTTP request and calls the ASGI app.
2. **RequestContextMiddleware** picks a request ID (a safe incoming `X-Request-ID`, or a new
   UUID4 hex), stores it in the `request_id_var` context variable and starts a timer.
3. **CORSMiddleware** answers browser preflight requests and adds CORS headers for allowed
   origins.
4. **BodySizeLimitMiddleware** refuses a body over `KNOWRIX_MAX_UPLOAD_BYTES` + 64 KiB with
   413, from `Content-Length` or while the bytes arrive (TD-044).
5. **FastAPI** matches the route under `/api/v1`, validates input, injects dependencies
   (`SettingsDep`, `SessionDep`, `CurrentUser`, `StorageDep`) and calls the endpoint.
6. The endpoint returns a **Pydantic schema**, which FastAPI serializes to JSON.
7. On an error, an **exception handler** builds the standard error body (see
   [API_DOCUMENTATION.md](API_DOCUMENTATION.md#error-format)).
8. The middleware adds the `X-Request-ID` response header and writes one access-log line.

Every log line written during the request carries the same `request_id`, because
`RequestIdFilter` reads it from the context variable.

## Application lifecycle

- **`create_app(settings, database=None, storage=None, embedder=None)`:** configures logging,
  builds the FastAPI app, stores settings on `app.state.settings` (read by `SettingsDep`,
  TD-048), creates `app.state.readiness_checks`, attaches the database (`PostgresDatabase`
  unless a test passes a fake), the file storage (`LocalFileStorage(settings.upload_dir)`
  unless a test passes its own) and the embedding model (`create_embedding_model(settings)`
  unless a test passes one; nothing is loaded until first use), adds middleware, registers
  exception handlers and mounts the v1 router.
- **Connections are lazy:** creating the engine does not connect. The first query opens a
  pooled connection, so the app starts even while the database is down (readiness then
  reports 503 until it is back).
- **`lifespan` startup:** logs "Starting Knowrix" with version and environment, then marks
  ingestion jobs interrupted by the last stop as failed (at most 10 s; skipped for a fake
  database; a database error only logs a warning, TD-056).
- **`lifespan` shutdown:** closes the database's connection pool and logs "Shutting down".

## Database access

1. An endpoint asks for `session: SessionDep`.
2. `get_session` opens an `AsyncSession` from `app.state.database.session_factory`.
3. A service (or, for simple reads, the endpoint) uses repositories, which run queries and
   `flush`, so database rules are checked immediately.
4. The caller runs `await session.commit()` when the unit of work is complete.
5. If anything raises before that, `get_session` rolls back; the session is always closed,
   right after the response is built and before background tasks run (TD-078).

| Failure | Becomes |
|---|---|
| Unique / foreign-key / restrict / check violation (`IntegrityError`) | 409 `conflict` |
| Connection refused or lost, pool exhausted | 503 `service_unavailable` |

On Windows the server needs the selector event loop for async psycopg: run with `--reload`, or
add `--loop asyncio:SelectorEventLoop` (TD-029, KNOWN_ISSUES KI-011).

## Authentication and authorization (Phase 3)

```
POST /auth/login ─► endpoint ─► AuthService.login ─► UserRepository / RefreshTokenRepository /
                                     │                AuditEventRepository ─► commit
                                     └─► security.py (verify Argon2id hash, sign JWT, new refresh token)

GET /auth/me ─► get_current_user (Depends):
                  Authorization: Bearer <jwt> ─► decode_access_token (signature, exp, type)
                  ─► UserRepository.get_with_role ─► active? ─► endpoint receives the User
```

| Piece | Role |
|---|---|
| `app/core/security.py` | The only code that knows how passwords are hashed and tokens are made and checked |
| `AuthService` | Registration, login, refresh (rotation, reuse detection), logout; writes audit events; commits |
| `get_current_user` / `CurrentUser` | Turns the bearer token into a `User`, re-read from the database on every request |
| `require_role(*names)` | Dependency factory: 403 unless the user's role is listed |
| `AuthenticationError` | 401 with `WWW-Authenticate: Bearer`; `AppError.headers` lets any error add headers |

Protect a future endpoint with `user: CurrentUser` (login required) or
`Depends(require_role("administrator"))` (role required). Decisions: TECHNICAL_DECISIONS
TD-034 to TD-040.

## Document management (Phase 4)

```
POST /documents/upload ─► BodySizeLimitMiddleware ─► endpoint (CurrentUser, UploadFile)
   ─► DocumentService.upload
        ├─► check_file in a worker thread: clean name, type by extension + content, size, SHA-256
        ├─► DocumentRepository.add ─► FileStorage.save("<document id>/<random id>.<ext>")
        └─► DocumentVersionRepository.add + AuditEventRepository.record ─► commit
            (on any failure after the save: the saved file is deleted again)

DELETE /documents/{id} ─► DocumentService.delete
   ─► get_visible(for_update) ─► delete rows + audit ─► commit ─► FileStorage.delete each file
```

| Piece | Role |
|---|---|
| `app/core/files.py` | The only code that decides whether an upload is acceptable (TD-043) |
| `app/core/storage.py` | The only code that reads or writes the upload folder; `FileStorage` lets a cloud store replace it (TD-042) |
| `DocumentService` | Ownership filter (`None` for administrators, TD-045), versions (TD-046), commit order (TD-047), audit events |
| `DocumentRepository` | Every query takes `owner_id`; `get_visible` can lock the row and load versions |
| `BodySizeLimitMiddleware` | Stops oversized requests before they are read (TD-044) |

Uploaded file contents are never logged or written to the audit log.

## Document ingestion (Phase 5)

```
POST /documents/upload (or /versions, or /process)
   ─► DocumentService: version + processing_jobs row (queued) + audit ─► commit
   ─► 201 / 202 sent to the client
   ─► BackgroundTasks: IngestionRunner.run(job_id)            (own database sessions)
        1. _start:   lock document, then job ─► job running, document processing ─► commit
        2. _extract: FileStorage.load ─► extract_document in a worker thread
                       ├─► parser by content type: pdf / word / webpage / plain_text
                       ├─► normalize_text on every piece of text
                       └─► blocks + positions + text hash + metadata (or an IngestionError)
        3. _finish:  lock document, then job ─► replace blocks, metadata, duplicate check
                     ─► job succeeded / failed, document ready / failed (newest version only)
                     ─► audit event ─► commit

Startup (lifespan): recover_interrupted_jobs ─► queued / running jobs marked failed
```

| Piece | Role |
|---|---|
| `app/ingestion/` | Pure parsing: bytes and a content type in, blocks out. No database, no FastAPI, so it can move to a Celery worker unchanged (Phase 15) |
| `extract_document` | Picks the parser, drops empty blocks, decides `needs_ocr` vs `no_text`, computes positions, the text hash and the shared metadata (TD-050, TD-054) |
| `IngestionRunner` | One job's life: start, extract, finish; never raises; logs only error types (TD-055, TD-057) |
| `recover_interrupted_jobs` | Marks jobs stopped by a restart as failed at startup (TD-056) |
| `DocumentService.process_again`, `get_content` | Re-queue a version (409 while it is being processed); read blocks of a `ready` document (TD-059) |

Locks are always taken document first, then job, in both the runner and the service, so they
cannot deadlock. Only the newest version changes the document's status.

## Chunking (Phase 6)

```
IngestionRunner._extract ─► worker thread: _read_and_chunk
     ├─► extract_document (Phase 5): blocks with positions, pages, sections
     └─► chunk_blocks(blocks, settings.chunking_config(), ApproximateTokenCounter())
           1. groups:  one per section when metadata-aware (heading-only sections join the
                       next), else the whole document
           2. units:   per block, by strategy: tokens (fixed); paragraph → sentences → lines →
                       words (recursive); sentences (sentence, semantic); table rows, or a
                       whole table that fits (metadata-aware)
           3. semantic only: mark topic changes (HashingEmbedder, window 2, up to 20%)
           4. pack:    fill chunks up to the size; start the next with whole trailing units
                       up to the overlap; every chunk = whole_text[start:end]
IngestionRunner._finish ─► ChunkRepository.replace + blocks + metadata (chunk_count,
                           chunking) ─► document ready ─► audit (chunks count) ─► commit

GET  /documents/{id}/chunks          ─► DocumentService.get_chunks (stored, paged)
POST /documents/{id}/chunks/preview  ─► DocumentService.preview_chunks: stored blocks ─►
                                        chunk_blocks + measure in a worker thread; nothing saved
```

| Piece | Role |
|---|---|
| `app/chunking/` | Pure chunking: no database, no FastAPI; used by the runner, the preview and the experiment script (TD-060) |
| `ChunkingConfig` | One configuration for every strategy; `describe()` is saved with each version's chunks (TD-060, TD-066) |
| `TokenCounter`, `Embedder` | Protocols, so other counters and models plug in without changing the engine (TD-063, TD-065); since Phase 7 the semantic strategy gets the real model through `ChunkingEmbedder` |
| `measure` | Chunk-shape metrics for the preview and Experiment D; not search quality (TD-068) |
| `DocumentService._ready_version` | One check for "the document is ready" shared by content, chunks and preview (409 otherwise) |

## Embeddings (Phase 7)

```
IngestionRunner._extract ─► worker thread: _read_chunk_and_embed
     ├─► extract_document, chunk_blocks (semantic: ChunkingEmbedder(app.state.embedder))
     ├─► embedder.spec()            model name, revision, dimensions (loads the model once)
     ├─► embedder.embed_documents   batches of KNOWRIX_EMBEDDING_BATCH_SIZE
     ├─► validate_vectors           one per chunk, right size, finite, non-zero → length 1
     └─► embedder.count_tokens      chunks over the model's limit → "truncated"
     (EmbeddingError → job failed: embedding_failed, nothing saved)
IngestionRunner._finish ─► chunks.replace ─► EmbeddingRepository.add_for_chunks ─►
                           metadata.embedding ─► document ready ─► audit (embedded) ─► commit

GET /documents/{id}/embeddings ─► DocumentService.get_embeddings: current model, counts per model
EmbeddingRepository.nearest    ─► SET LOCAL hnsw.iterative_scan ─► nearest_query: chunks of
                                  ready documents, newest version, owner/document/type filters,
                                  ORDER BY embedding::vector(N) <=> query (per-model HNSW index)
python -m app.embeddings.backfill [--prune] ─► versions_missing ─► per document: lock,
                                  chunks_without, embed, validate, store, audit, commit
```

| Piece | Role |
|---|---|
| `EmbeddingModel` Protocol | `spec()`, `embed_documents`, `embed_query`, `count_tokens`, `max_tokens`: anything that embeds text plugs in (TD-072) |
| `FastEmbedModel` | ONNX model through fastembed (TD-070); loaded lazily behind a lock; version = Hugging Face revision (TD-074) |
| `HashingEmbeddingModel` | Stand-in for tests (`KNOWRIX_EMBEDDING_PROVIDER=hashing`): no download, deterministic |
| `app.state.embedder` | One model per process, shared by requests and background runs (`EmbedderDep`) |
| `indexing.py` | Index name, index SQL and the search expression for a model, kept in one place so they always match (TD-071) |
| `nearest_query` | The search query, separate from the session so tests can `EXPLAIN` it; Phase 8's search endpoint builds on it |

## Dense retrieval (Phase 8)

```
POST /search ─► SearchRequest (checked) ─► SearchService (owner filter: caller, or all for
                administrators; 503 on EmbeddingError; logs counts and timings only)
             ─► DenseRetriever.retrieve
                  ├─► worker thread: embedder.spec(), embed_query(prefix + question),
                  │   validate_vectors (length 1)
                  ├─► EmbeddingRepository.nearest: SET LOCAL hnsw.iterative_scan
                  │   (+ ef_search) ─► nearest_query (HNSW, filters, newest ready version)
                  └─► RetrievedChunk per row: rank, score = 1 − distance (0–1), provenance
             ─► SearchResponse (retriever, model, top_k, results, timings_ms)

experiments/retrieval_evaluation.py
   memory:  load_corpus ─► chunk_blocks ─► embed ─► exact cosine top 10 ─► score_question
   service: upload corpus ─► POST /search per question ─► score_question ─► latency
   both scored against evaluation/datasets/knowrix_docs_v1.json (evidence_spans)
```

| Piece | Role |
|---|---|
| `RetrievedChunk` | One result shape for every retriever, so fusion and reranking (Phases 10–11) work on any of them |
| `DenseRetriever` | Independent of FastAPI; takes a session and a model, so it can run in workers or evaluations |
| `evaluation.py` | Relevance by evidence passages in the text, not by chunk IDs, so different chunkings are comparable (TD-076) |

## Sparse (keyword) retrieval (Phase 9)

```
upload ─► ChunkRepository.replace ─► INSERT chunks ─► PostgreSQL computes search_vector =
          knowrix_search_vector(content) (english words + whole identifiers), GIN index

POST /search {"retriever": "sparse"} ─► SearchRequest (min_score refused) ─► SearchService
   ─► SparseRetriever.retrieve
        ├─► split_phrases ("…" phrases)
        ├─► TextSearchRepository.analyse: lexemes = knowrix_search_vector(question),
        │   phrases = phraseto_tsquery (empty ones dropped)   [nothing found ─► no results]
        ├─► TextSearchRepository.search ─► bm25_query:
        │     stats (N, average length: caller's searchable chunks)
        │     matched (searchable chunks with any word, GIN)
        │     frequencies (ts_filter(setweight(...)) keeps the question's words, tf)
        │     document_frequency ─► scored (BM25 k1, b) ─► filters, phrases ─► top K
        └─► RetrievedChunk per row: rank, BM25 score, provenance
   ─► SearchResponse (retriever "sparse", model null, ranking {bm25, k1, b}, timings)
```

| Piece | Role |
|---|---|
| `knowrix_search_vector` (SQL) | The single definition of searchable words, used for chunks and questions (TD-079) |
| `search_scope.py` | One visibility rule for both retrievers, so they cannot disagree on what a user may see |
| `SparseRetriever` | Same interface and result type as `DenseRetriever`; Phase 10 runs both and fuses them |

## Hybrid retrieval (Phase 10)

```
POST /search/hybrid ─► HybridSearchRequest (fusion overrides checked) ─► SearchService
   (owner filter; FusionSettings = request values or KNOWRIX_SEARCH_HYBRID_* defaults)
   ─► HybridRetriever.retrieve (needs the app's session factory: SessionFactoryDep)
        ├─ asyncio.gather ──┬─► session A ─► DenseRetriever  (top max(candidates, top_k))
        │                   └─► session B ─► SparseRetriever (same, same scope + filters)
        │   (a retriever with weight 0 is skipped; any error is raised: 503 for the model)
        ├─► fusion.fuse: RRF Σ w/(k + rank) or weighted min-max; duplicates merged;
        │   ties: best single rank, then chunk ID
        └─► top K RetrievedChunk with fused score and sources {dense, sparse: rank, score}
   ─► SearchResponse (retriever "hybrid", model, ranking, fusion, timings: dense, sparse,
      retrieval, fusion, total)
```

| Piece | Role |
|---|---|
| `fusion.py` | Pure functions, so experiments fuse exactly as the service does (EXP-G-1) |
| `HybridRetriever` | Reuses both retrievers unchanged; one session each, because one session cannot run two queries at once |
| `sources` | Explains each result: which retriever found it and where; Phase 11's reranker starts from these candidates |

## Reranking and the retrieval step (Phase 11)

```
POST /search/retrieve ─► RetrieveRequest (fusion and rerank overrides) ─► SearchService
   ─► RerankedRetriever.retrieve
        ├─► HybridRetriever.retrieve(top_k = max(rerank candidates, top_k))   [TD-081]
        ├─► worker thread: reranker.score(question, candidate texts)
        │     CrossEncoderReranker: loaded on first use behind a lock (fastembed, ONNX),
        │     input cut at KNOWRIX_RERANK_MAX_TOKENS; errors → RerankError → 503
        ├─► sort by reranker score (ties: fused order) ─► top K
        └─► each result: reranker score, sources {dense, sparse, hybrid: rank, score}
   ─► SearchResponse (retriever "hybrid", model, ranking, fusion, reranking {model,
      candidates}, timings: hybrid_*, rerank, total)
   (rerank.enabled = false: the hybrid result as is)
```

| Piece | Role |
|---|---|
| `Reranker` Protocol | Any model that scores (question, text) pairs; the app holds one per process (`app.state.reranker`, like the embedder) |
| `QUANTIZED_MODELS` | Registers the int8 ONNX files of the ms-marco MiniLM models with fastembed |
| `RerankedRetriever` | Candidate generation, scoring, ranking and top-N selection in one place; Phase 12 calls it for answers |

## Answers (Phases 12 and 13)

```
POST /chat ─► ChatRequest ─► ChatService.prepare
   ├─► conversation: one of the caller's (404 otherwise) or a new one (committed)
   ├─► history: last KNOWRIX_CHAT_HISTORY_TURNS exchanges, as plain text
   ├─► RerankedRetriever (TD-082): top KNOWRIX_CHAT_RETRIEVAL_TOP_K chunks
   ├─► select_context: dedupe, best first, ≤ KNOWRIX_CHAT_CONTEXT_TOKENS
   ├─► upload dates of the sources (EvidenceRepository)
   ├─► assess_evidence: best reranker score against the model's cut-offs (TD-084)
   │     weak ─► question words that no searchable document contains?
   ├─► before_generation: no results / low relevance / unknown words ─► model not asked
   ├─► find_conflicts between the sources
   └─► LLMRequest: SYSTEM_PROMPT + history + one citable document per chunk + question
 ─► answer (JSON)            or  stream (Server-Sent Events)
   provider.stream ─► TextDelta / CitationDelta / Completed  (abstained: model not called)
   ─► check_answer: verify citations, segments, unsupported claims, status
   ─► after_generation: no valid citation ─► "not found", the draft kept in the metadata
   ─► answer_cost ─► save question, answer, citations (stream: its own session, TD-078)
   ─► ChatResponse (status, answer, segments, citations, sources, uncertainty,
                   evidence, abstention, conflicts, usage, cost)
```

| Piece | Role |
|---|---|
| `LLMProvider` | One interface: `AnthropicProvider` (Claude through the SDK) or `FakeLLMProvider` (tests, no key); held per process in `app.state.llm_provider` |
| Citations API | Each chunk is its own document; cited character ranges map to the document version's text by adding the chunk's start (TD-083) |
| `check_answer` | Nothing unsupported is shown as verified: every citation re-checked, uncited claims listed |
| `assess_evidence`, `abstention.py` | The decision not to answer rests on measured scores, not on the model's opinion; every abstention has a reason (TD-084) |
| `find_conflicts` | A cheap hint that sources may disagree, with the newer one named; no model involved |
| `EvidenceRepository` | Words no document mentions (same scope as search), upload dates, superseded chunks |
| `generation_metadata` | Everything needed to explain or reproduce an answer: status, prompt version, sources, retrieval settings, uncertainty, timings |

## Evaluation (Phase 14)

```
POST /evaluation/datasets ─► frozen version (hash of the questions; same questions → same version)
POST /evaluation/run (administrators) ─► EvaluationService.start_run
   ├─► the caller's ready documents: text from their blocks, a fingerprint
   ├─► every evidence quote found exactly once in them (422 otherwise)
   ├─► paid model? max_cost_usd required, at most KNOWRIX_EVALUATION_MAX_COST_USD
   ├─► advisory lock: one run at a time (409 otherwise)
   └─► run row: config (settings, models, prompt and judge versions, commit), corpus
 ─► 202, then in the background: EvaluationRunner.run, one session per question
   retrieval: dense / sparse / hybrid / rerank ─► score_question (Recall@K, MRR, NDCG@K, …)
   answers:   AnswerEngine (the code of POST /chat) ─► context, citation, abstention metrics
              judge (optional) ─► faithfulness, citation support, answer relevance
   ─► evaluation_results row per question (committed at once)
   ─► summarise ─► run.metrics; status succeeded / failed (limit, model not configured)
GET /evaluation/compare ─► paired bootstrap per metric, changed settings, warnings
```

| Piece | Role |
|---|---|
| `AnswerEngine` | Extracted from the chat service, so an evaluation measures exactly what users get |
| Evidence spans | Relevance by located quotes, not chunk IDs: runs with different chunking stay comparable (TD-076) |
| `evaluation_results` | Each question's metrics and what happened, so a mean can always be explained |
| `run_config` / `corpus` | What decides the results is stored with them; `compare` lists what changed |
| `compare.py` | A difference is called a change only when its 95% interval excludes 0 |
| `app.admin` | The only way to make an administrator: needs the server and its database settings |

## Observability (Phase 17)

```
request ─► OpenTelemetry middleware: server span "POST /api/v1/chat" (one trace per request)
   ├─► RequestContextMiddleware: knowrix.request_id on the span, X-Trace-ID on the response
   ├─► database spans (SQL with placeholders)     ├─► embeddings <model>
   ├─► retrieval.hybrid ─► retrieval.dense, retrieval.sparse, retrieval.fusion
   ├─► retrieval.rerank ─► answer.context ─► chat <model> (GenAI attributes, no content)
   └─► upload: apply_async/knowrix.ingestion ─► worker: run/knowrix.ingestion ─► job.ingestion
                                                ─► job.embedding ─► embeddings <model>
traces  ─► OTLP/HTTP ─► Jaeger (127.0.0.1:4318, UI :16686)
metrics ─► GET /metrics (Prometheus text) and OTLP push ─► Prometheus (:9090) ─► Grafana (:3000)
logs    ─► stdout, JSON with request_id, trace_id, span_id
```

| Piece | Role |
|---|---|
| `setup_telemetry` | Global providers, once per process: `knowrix-api` or `knowrix-worker` |
| `step()` | A span and a `knowrix.step.duration` sample for any block of work |
| `InstrumentedProvider` | Wraps the model provider: GenAI span, duration and token metrics |
| Health monitor | Readiness checks, waiting jobs and dead letters as gauges every 30 s |
| Alert rules | `observability/prometheus/alerts.yml`, shown in Prometheus (no notifications) |

## Caching and limits (Phase 16)

```
request ─► rate limit (Redis INCR per group and user/address; 429 over the limit)
search  ─► fingerprint of the searched documents (count, latest updated_at: PostgreSQL)
        ─► Redis GET ret:<kind>:<scope>:<fingerprint>:<hash of question and settings>
             hit  ─► the stored result (cached: true)
             miss ─► search (question vector: Redis first, by model version) ─► store later
answer  ─► the same for the retrieval step, then Redis GET ans:<user>:<hash of the request>
             hit  ─► replay (checked again, cost 0)   miss ─► model ─► store if complete
```

| Piece | Role |
|---|---|
| Fingerprint | Makes every cached result of a scope stale the moment a document changes; no invalidation message to lose |
| Breaker | A Redis error turns the cache (or the limiter) off for 30 s instead of slowing every request |
| `store_later` | A miss does not wait for the cache write |
| Per-user limits | Storage quota at upload; daily spending checked before a question is answered |
| `GET /system/stats` | Hits, misses, refusals and the database pool of this process |

## Background jobs (Phase 15)

```
POST /documents/upload ─► version + ingestion job (queued), committed
   └─► dispatcher.submit ─► Celery: send `knowrix.ingestion(job_id)` to Redis (queue ingestion)
                            inline: run after the response (tests)
worker (python -m celery -A app.worker worker --pool threads)
   ├─► IngestionRunner.run: claim (locks: document, then job; skip if finished, not due,
   │     or running with a fresh heartbeat) ─► heartbeat every 15 s
   │     read + chunk (thread) ─► save blocks, chunks; new embedding job ─► send it
   ├─► EmbeddingRunner.run: claim ─► embed (thread) ─► save vectors ─► document ready
   │     temporary failure ─► queued, next_attempt_at, sent again with a countdown
   │     last try / file unreadable ─► failed (+ dead_lettered_at), chunks removed
   └─► sweep at startup and every 60 s: abandoned or lost jobs sent again,
         evaluation runs with a stopped heartbeat closed
```

| Piece | Role |
|---|---|
| PostgreSQL | The source of truth for every job; a message only says which job to run |
| Redis | The queue (three queues), with a password and an append-only file |
| Claim | Makes a duplicate message harmless and lets a new worker take over an abandoned job |
| Heartbeat and lease | Tell a slow job from a dead one (15 s / 120 s) |
| Dead letters | Jobs that failed for a temporary reason on their last try, listed for administrators |
| `GET /jobs/workers` | Workers, what they run, queue lengths, job counts |

## Configuration

`Settings` in `app/core/config.py` reads, in priority order: values passed in code (tests),
environment variables, `.env`, then defaults. Invalid values stop the app at startup.

| Variable | Default | Values |
|---|---|---|
| `KNOWRIX_ENVIRONMENT` | `development` | `development`, `test`, `production` |
| `KNOWRIX_DEBUG` | `false` | bool (currently unused, KI-009) |
| `KNOWRIX_LOG_LEVEL` | `INFO` | `DEBUG` … `CRITICAL` |
| `KNOWRIX_LOG_FORMAT` | `json` | `json`, `console` |
| `KNOWRIX_CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list of origins |
| `KNOWRIX_API_V1_PREFIX` | `/api/v1` | string |
| `KNOWRIX_DATABASE_HOST` | `127.0.0.1` | string |
| `KNOWRIX_DATABASE_PORT` | `5432` | 1–65535 |
| `KNOWRIX_DATABASE_NAME` | `knowrix` | string |
| `KNOWRIX_DATABASE_USER` | `knowrix` | string |
| `KNOWRIX_DATABASE_PASSWORD` | empty | secret; must match `POSTGRES_PASSWORD` in the root `.env` |
| `KNOWRIX_DATABASE_POOL_SIZE` | `5` | ≥ 1 |
| `KNOWRIX_DATABASE_MAX_OVERFLOW` | `10` | ≥ 0 |
| `KNOWRIX_DATABASE_POOL_TIMEOUT` | `30.0` | seconds, > 0 |
| `KNOWRIX_DATABASE_ECHO` | `false` | log every SQL statement (values stay hidden) |
| `KNOWRIX_JWT_SECRET_KEY` | empty | secret, at least 32 characters; the app refuses to start without it |
| `KNOWRIX_JWT_ALGORITHM` | `HS256` | only `HS256` |
| `KNOWRIX_ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | 1–60 |
| `KNOWRIX_REFRESH_TOKEN_EXPIRE_DAYS` | `7` | 1–30 |
| `KNOWRIX_UPLOAD_DIR` | `uploads` | folder for uploaded files; relative paths are inside `backend/` |
| `KNOWRIX_MAX_UPLOAD_BYTES` | `26214400` (25 MB) | 1 byte – 1 GiB |
| `KNOWRIX_INGESTION_MAX_PAGES` | `2000` | 1 – 100,000; PDFs with more pages are refused when their text is read |
| `KNOWRIX_CHUNKING_STRATEGY` | `recursive` | `fixed`, `recursive`, `sentence`, `semantic` (TD-061, TD-066) |
| `KNOWRIX_CHUNK_SIZE_TOKENS` | `512` | 32 – 8192 |
| `KNOWRIX_CHUNK_OVERLAP_TOKENS` | `64` | ≥ 0 and smaller than the chunk size (checked at startup) |
| `KNOWRIX_CHUNKING_METADATA_AWARE` | `true` | bool: never mix sections, keep tables that fit whole (TD-062) |
| `KNOWRIX_EMBEDDING_PROVIDER` | `fastembed` | `fastembed` (real models), `hashing` (stand-in for tests) (TD-072) |
| `KNOWRIX_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | any model fastembed supports; a new model needs a migration with its HNSW index (TD-071, TD-074) |
| `KNOWRIX_EMBEDDING_BATCH_SIZE` | `32` | 1 – 512 |
| `KNOWRIX_EMBEDDING_CACHE_DIR` | `.models` | folder for downloaded models; relative paths are inside `backend/` |
| `KNOWRIX_EMBEDDING_THREADS` | unset | 1 – 64; unset lets ONNX Runtime decide (6 gave no gain here, EXP-E-1) |
| `KNOWRIX_EMBEDDING_QUERY_PREFIX` | empty | text put before every search question before embedding, at most 200 characters (TD-077) |
| `KNOWRIX_SEARCH_DEFAULT_TOP_K` | `10` | 1 – 50: results when a request gives no `top_k` |
| `KNOWRIX_SEARCH_HNSW_EF_SEARCH` | unset | 1 – 1000: HNSW candidates per search; unset = pgvector's 40 |
| `KNOWRIX_SEARCH_BM25_K1` | `1.2` | above 0, at most 10: how fast repeated words stop adding to a keyword score (TD-079) |
| `KNOWRIX_SEARCH_BM25_B` | `0.75` | 0 – 1: how much longer chunks are held back in keyword search |
| `KNOWRIX_SEARCH_HYBRID_METHOD` | `rrf` | `rrf` or `weighted`: how hybrid search fuses (TD-081) |
| `KNOWRIX_SEARCH_RRF_K` | `60` | 0 – 1000: the RRF constant |
| `KNOWRIX_SEARCH_HYBRID_CANDIDATES` | `20` | 1 – 50: chunks each retriever contributes to fusion |
| `KNOWRIX_SEARCH_HYBRID_DENSE_WEIGHT`, `..._SPARSE_WEIGHT` | `1.0` | 0 – 10: each retriever's weight in fusion |
| `KNOWRIX_RERANK_ENABLED` | `true` | rerank in `POST /search/retrieve` unless a request switches it off (TD-082) |
| `KNOWRIX_RERANK_PROVIDER` | `fastembed` | `fastembed` (real model) or `word-overlap` (test stand-in) |
| `KNOWRIX_RERANK_MODEL` | `knowrix/ms-marco-MiniLM-L-6-v2-int8` | fastembed cross-encoder name, or one of the registered int8 models |
| `KNOWRIX_RERANK_CANDIDATES` | `10` | 1 – 50 fused candidates the reranker reads |
| `KNOWRIX_RERANK_MAX_TOKENS` | `512` | 32 – 512 tokens of question + chunk the model reads |
| `KNOWRIX_RERANK_THREADS` | unset | 1 – 64; unset lets ONNX Runtime decide |
| `KNOWRIX_LLM_PROVIDER` | `anthropic` | `anthropic` (Claude) or `fake` (stand-in, no network) (TD-083) |
| `KNOWRIX_LLM_MODEL` | `claude-opus-5-5` | the Claude model for answers |
| `KNOWRIX_LLM_EFFORT` | `medium` | `low`, `medium`, `high`, `xhigh`, `max` |
| `KNOWRIX_LLM_MAX_TOKENS` | `16000` | 256 – 64,000: longest answer |
| `KNOWRIX_LLM_TIMEOUT_SECONDS`, `..._MAX_RETRIES` | `120`, `2` | per request; the SDK retries temporary errors |
| `KNOWRIX_LLM_REFUSAL_FALLBACK` | `true` | server-side fallback model after a safety decline |
| `KNOWRIX_ANTHROPIC_API_KEY` | empty | secret, only in `backend/.env`; empty: the SDK's own credentials |
| `KNOWRIX_LLM_PRICES` | Opus / Sonnet / Haiku 5.5 | USD per million tokens, for recorded costs |
| `KNOWRIX_CHAT_RETRIEVAL_TOP_K` | `8` | 1 – 20 chunks considered for context |
| `KNOWRIX_CHAT_CONTEXT_TOKENS` | `3000` | 200 – 50,000 approximate tokens of context |
| `KNOWRIX_CHAT_HISTORY_TURNS` | `3` | 0 – 10 earlier exchanges sent with a follow-up |
| `KNOWRIX_EVIDENCE_ABSTENTION_ENABLED` | `true` | withhold answers when the evidence is too weak (TD-084) |
| `KNOWRIX_EVIDENCE_THRESHOLDS` | −4 / −1 for the default reranker | JSON: reranking model → `abstain_below`, `weak_below` (checked at startup) |
| `KNOWRIX_CHAT_WITHHOLD_UNCITED` | `true` | replace an answer without any valid citation by "not found" |
| `KNOWRIX_CHAT_STALE_AFTER_DAYS` | `365` | 1 – 36,500: older sources are marked `stale` |
| `KNOWRIX_EVALUATION_JUDGE_MODEL`, `..._JUDGE_EFFORT` | `claude-opus-5-5`, `medium` | the judge in answer runs (the provider's stand-in when `KNOWRIX_LLM_PROVIDER=fake`) |
| `KNOWRIX_EVALUATION_MAX_COST_USD` | `5` | the most one run may be allowed to spend |
| `KNOWRIX_EVALUATION_CONCURRENCY` | `4` | 1 – 16 questions at once with a real model |
| `KNOWRIX_GIT_COMMIT` | empty | stored with each run; empty: read from the Git folder |
| `KNOWRIX_TASK_BACKEND` | `celery` | `celery`: Redis and workers; `inline`: inside the API (tests) |
| `KNOWRIX_REDIS_HOST`, `..._PORT`, `..._DB`, `..._PASSWORD` | `127.0.0.1`, `6379`, `0`, empty | the queue; the password only in `.env` |
| `KNOWRIX_JOB_MAX_ATTEMPTS`, `..._RETRY_BASE_SECONDS` | `3`, `30` | tries for a temporary failure; waits 30 s, 2 min, … |
| `KNOWRIX_JOB_HEARTBEAT_SECONDS`, `..._LEASE_SECONDS` | `15`, `120` | heartbeat interval; silence before a job is taken over (≥ 2 heartbeats) |
| `KNOWRIX_JOB_RESEND_AFTER_SECONDS`, `..._SWEEP_SECONDS` | `600`, `60` | a queued job not started is sent again; how often workers check |
| `KNOWRIX_WORKER_CONCURRENCY` | `2` | jobs per worker process |
| `KNOWRIX_CLEANUP_ENABLED`, `..._SECONDS`, `..._FILE_AGE_SECONDS` | `true`, `3600`, `86400` | hourly clean-up of expired tokens and unused files older than a day |
| `KNOWRIX_CACHE_BACKEND` | `redis` | `redis`, `memory` (this process) or `none` |
| `KNOWRIX_CACHE_QUERY_EMBEDDING_TTL_SECONDS`, `..._RETRIEVAL_TTL_SECONDS`, `..._ANSWER_TTL_SECONDS` | a week, 10 min, 1 h | how long entries live |
| `KNOWRIX_CACHE_ANSWERS_ENABLED` | `true` | replay answers to exactly the same request |
| `KNOWRIX_RATE_LIMIT_ENABLED`, `KNOWRIX_RATE_LIMITS` | `true`, see TD-088 | JSON: group → `"<count>/<second|minute|hour|day>"` |
| `KNOWRIX_STORAGE_QUOTA_BYTES` | 1 GB | total stored file size per user (0 = none) |
| `KNOWRIX_CHAT_DAILY_SPEND_LIMIT_USD` | `5` | answer cost per user per UTC day (0 = none) |
| `KNOWRIX_TRACING_EXPORTER`, `KNOWRIX_OTLP_TRACES_ENDPOINT` | `none`, `http://127.0.0.1:4318/v1/traces` | `otlp`, `console` or `none` |
| `KNOWRIX_METRICS_ENDPOINT_ENABLED`, `KNOWRIX_METRICS_TOKEN` | `true`, empty | `GET /metrics`, optionally behind a bearer token |
| `KNOWRIX_METRICS_OTLP_ENDPOINT`, `..._EXPORT_SECONDS` | empty, `15` | push metrics to Prometheus (`http://127.0.0.1:9090/api/v1/otlp/v1/metrics`) |
| `KNOWRIX_HEALTH_MONITOR_SECONDS` | `30` | how often dependency, job and dead-letter gauges are refreshed |
| `KNOWRIX_DATABASE_CONNECT_TIMEOUT_SECONDS`, `..._STATEMENT_TIMEOUT_SECONDS` | `5`, `60` | give up connecting; stop any single statement (Phase 18) |

`get_settings()` is cached (`lru_cache`), so `.env` is read once per process.

## Logging

| Format | Use | Example |
|---|---|---|
| `console` | Local development | `2026-12-02 14:24:28,729 INFO [-] knowrix: Starting Knowrix` |
| `json` | Production; one JSON object per line | `{"timestamp": "...", "level": "INFO", "logger": "knowrix.access", "message": "GET /api/v1/health 200", "request_id": "...", "status_code": 200, "duration_ms": 0.3}` |

- Since Phase 17 every line also has `trace_id` and `span_id` (or `-` outside a trace), so a
  log line leads to its trace in Jaeger, and the console format shows `[request_id trace_id]`.
- Uvicorn's server logs go through the same handler. Uvicorn's own access log is disabled
  because `knowrix.access` replaces it.
- Fields passed with `extra=` become JSON fields.

## Readiness checks

A readiness check is an async function that raises if its dependency is unavailable. The
readiness endpoint runs all registered checks concurrently (`asyncio.gather`), each limited
to 2 seconds (`asyncio.wait_for`). `attach_database(app, database)` registers the database's
`ping()` (`SELECT 1`); later phases add Redis and the workers the same way.

## Design principles applied in Phases 1 to 18

- **Fail fast:** invalid configuration, or a missing JWT secret, stops startup with a clear
  error.
- **Thin endpoints:** endpoints call one service method; services hold the rules and commit.
- **Testability:** the factory, dependency overrides and the Database Protocol let tests run
  with no server, no `.env` and no real database.
- **Safe by default:** generic error messages, no echoed input, docs off in production,
  restricted CORS (see [SECURITY.md](SECURITY.md)).
- **The database enforces the rules:** uniqueness, lowercase emails, valid statuses, vector
  sizes and delete behaviour are constraints, so they hold even for code that has bugs.
- **Explicit over implicit:** no lazy loading, no auto-commit; every schema change is a
  reviewed migration.
- **Never trust the client:** file types are proven by content, file names never reach the
  disk, and another user's document looks the same as one that does not exist.
- **Treat file contents as hostile:** every parser failure becomes a fixed, safe message;
  size, page and decompression limits are checked before the expensive work; slow work runs
  after the response, off the event loop.
- **Keep the core independent:** the ingestion and chunking packages know nothing about HTTP
  or the database, so the same code can run in a background worker later.
- **Keep provenance exact:** every block and chunk records where it is in the version's
  text, and every chunk is an exact slice of it, so answers can always be traced back.
- **Measure before deciding:** chunking strategies are compared with recorded numbers
  (EXPERIMENT_LOG); decisions that depend on search quality stay provisional until it is
  measured.
- **Evaluate what users get:** evaluation runs call the same answering code as `POST /chat`,
  store everything that decides their results, and call a difference a change only when it is
  larger than the noise of the question set (Phase 14).
- **One source of truth:** a job's state lives in PostgreSQL; the queue only carries "run job
  X", so a lost or repeated message can delay work but never lose or double it (Phase 15).
- **A cache never decides correctness:** keys hold everything that changes a result, staleness
  is decided by the database, and a cache failure is only a slower request (Phase 16).
- **Observe without exposing:** traces and metrics say what happened and how long it took,
  never what a user asked, uploaded or was told (Phase 17).
- **Every wait has a limit:** connections, statements, Redis calls and model answers all time out,
  so a failing dependency costs seconds, not minutes (Phase 18).
