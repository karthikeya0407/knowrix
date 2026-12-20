# Backend Phase 7 Completion Report: Embedding Engine and Vector Storage

- **Date:** 2026-12-20 (started and finished the same day)
- **Status:** Complete. Built, tested, documented and committed by Claude, on the user's
  instruction of 2026-12-20 to complete every phase without waiting for approval phrases
  (the user is still asked for keys, payments and paid choices).
- **Commits:** `c5b29ba` (code: 29 files), documentation commit to follow

## Objective

Generate and store embeddings for every chunk, consistently and versioned (master
instruction): choose the model by measurement, batch, validate, record the model's name,
version and size, and support replacing the model without rewriting the application. Vector
storage in PostgreSQL with pgvector, with an index that is measured, not assumed.

## Delivered

| Deliverable | Evidence |
|---|---|
| Embedding interface | `EmbeddingModel` Protocol (`spec`, `embed_documents`, `embed_query`, `count_tokens`, `max_tokens`) and `EmbeddingSpec` (name, version, dimensions) in `app/embeddings/base.py` |
| Real model | `FastEmbedModel`: fastembed on ONNX Runtime (CPU), loaded on first use behind a lock, version = Hugging Face snapshot revision, the model's own tokenizer for counting (TD-070, TD-074) |
| Default model | `BAAI/bge-small-en-v1.5`, 384 dimensions, 512-token limit, chosen from 4 measured models (EXP-E-1, TD-072) |
| Stand-in for tests | `HashingEmbeddingModel` (no download; never a zero vector) selected with `KNOWRIX_EMBEDDING_PROVIDER=hashing` |
| Batching and validation | Batches of `KNOWRIX_EMBEDDING_BATCH_SIZE` (32); every vector checked (count, size, finite, non-zero) and scaled to length 1 (`validate_vectors`) |
| Pipeline | Embedding in the ingestion job right after chunking; chunks and vectors saved in the commit that makes a document `ready`; `embedding_failed` with a clear message otherwise; `embedding` in the version's metadata (model, version, dimensions, chunks, truncated); `embedded` count in the audit event (TD-073) |
| Vector storage and index | One `embeddings` table for every model; migration `72fe9ed984fc` adds a partial expression HNSW index per model (bge-small: `vector(384)`, cosine, `m` 16, `ef_construction` 64) and a B-tree on model name and version (TD-071) |
| Search query | `EmbeddingRepository.nearest` / `nearest_query`: nearest chunks of ready documents, newest version only, owner, document and content-type filters, through the HNSW index, with iterative index scans so filters do not empty the result |
| Model replacement | Change `KNOWRIX_EMBEDDING_MODEL`, add its index migration, run `uv run python -m app.embeddings.backfill`, then `--prune` (TD-074) |
| Endpoint | `GET /api/v1/documents/{id}/embeddings`: current model, chunk and embedded counts, `complete`, recorded `embedding`, vectors per model ([API_DOCUMENTATION.md](../API_DOCUMENTATION.md#document-endpoints)) |
| Semantic chunking | The semantic strategy and its preview now use the real model (KI-035 fixed) |
| Experiments | `experiments/embedding_comparison.py` (Experiment E part 1, EXP-E-1); `experiments/vector_index_benchmark.sql` (HNSW, IVFFlat, exact) |
| Tests | 28 new: 17 unit tests (one uses the real model when it is downloaded), 11 end-to-end against PostgreSQL; 3 test files updated (249 in total) |

Code size: `app/embeddings/` 495 lines, `app/repositories/embeddings.py` 207 lines.

## New dependencies

| Package | Version | Why | Check |
|---|---|---|---|
| fastembed | 0.10.0 | Runs Hugging Face embedding models from ONNX exports (TD-070) | PyPI; loaded under Smart App Control twice |
| onnxruntime (with fastembed) | 1.32.0 | Microsoft's inference engine | Loaded under Smart App Control twice |
| tokenizers, huggingface-hub, hf-xet, numpy, and smaller helpers (with fastembed) | as in `uv.lock` | Tokenizing, model download, arrays | PyPI, pinned in `uv.lock` |

**Not added:** sentence-transformers and PyTorch. Tried in a throwaway environment
(`D:\p7-sandbox`): Smart App Control blocked PyTorch's core library on both tries, and Smart
App Control stays on.

## Verification (2026-12-20)

| Check | Result |
|---|---|
| `uv run python -m pytest` | ✅ 249 passed in 27.62 s (33.45 s in the run just before the commit) |
| `uv run python -m pytest -m "not integration"` | ✅ 168 passed, 81 deselected in 3.49 s |
| The real-model test (bge-small downloaded) | ✅ passed: 384 dimensions, 40-character revision, limit 512, related sentences closer |
| `uv run ruff format --check .` / `ruff check .` | ✅ 95 files already formatted / All checks passed |
| `alembic upgrade head` on the development database, `downgrade -1`, `upgrade head` again; `alembic check` | ✅ all ran; no new upgrade operations; `72fe9ed984fc (head)` |
| Live check on port 8001 with the real model (Claude, HTTP requests from a script, throwaway account) | ✅ upload → `ready` in 2.2 s; `/embeddings`: bge-small, 384, revision `aa8f8b060e…`, 7 of 7 chunks, complete, 0 truncated; semantic preview with the real model 200; another user 404; no login 401; delete 204, then 404; no errors in the server log |
| Backfill command on the development database | ✅ ran; nothing to do (its only document was never processed) |
| Staged diff scanned before the commit | ✅ 29 files; no `.env`, `.models`, `uploads` or `.vscode`; no real secret value; no tokens; no private email |
| Commit uses the GitHub noreply email; `main` pushed | ✅ `e35f084..c5b29ba` |

Full results: [TESTING_REPORT.md](../TESTING_REPORT.md).

## Experiment E, part 1 (summary)

On the project's 22 documentation files (399 default chunks, 95,944 approximate tokens):

| Model | Dims | Limit | Chunks/s | Over limit | Bytes/vector |
|---|---|---|---|---|---|
| BAAI/bge-small-en-v1.5 | 384 | 512 | 19.4 (13.8–14.7 in later runs) | 2 | 1544 |
| all-MiniLM-L6-v2 | 384 | 256 | 59.5 | 146 | 1544 |
| snowflake-arctic-embed-s | 384 | 512 | 21.1 | 2 | 1544 |
| bge-base-en-v1.5 | 768 | 512 | 6.4 | 2 | 3080 |

- The models' tokenizers count **4.4% fewer** tokens than the approximate counter, so the
  approximate counter stays for chunking (KI-034, accepted).
- all-MiniLM is 3× faster but would cut off 37% of the chunks; bge-base is 3× slower with
  double the storage. **bge-small is the default**; search quality decides finally in
  Phase 8 (Experiment E part 2).
- 6 threads instead of ONNX Runtime's default: no gain. Sorting by length: under 5%.

Full table and method: [EXPERIMENT_LOG.md](../EXPERIMENT_LOG.md) EXP-E-1.

## Vector index (summary)

20,000 synthetic 384-dimension vectors in overlapping clusters, 50 queries, inside
PostgreSQL ([PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md)):

| Method | p50 ms | p95 ms | Recall@10 | Build |
|---|---|---|---|---|
| Exact (no index) | 7.88 | 9.55 | 1.000 | — |
| HNSW, `ef_search` 40 | 0.62 | 0.86 | 1.000 | 4.6 s, 39 MB |
| IVFFlat, 10 probes | 0.55 | 0.77 | 0.970–0.976 | 0.9 s, 32 MB |
| IVFFlat, 1 probe | 0.09 | 0.13 | 0.846–0.918 | |

HNSW was chosen: full recall at under a millisecond, and it works from an empty table, while
IVFFlat learns its lists from data that must already exist. On random vectors (no structure)
every index loses recall; real embeddings are clustered, and Phase 8 measures recall on them.

## Security review

- Ownership: `/embeddings` follows the document rule (404 / 401); the search query filters by
  owner and joins through the document, so one user's search never returns another user's
  chunks (tested with an identical document of another user).
- Only ready documents' newest versions are searchable.
- No document text leaves the machine: embedding is local; Hugging Face telemetry is off;
  the only network use is the one-time model download from Hugging Face.
- Failures show a fixed message; logs keep the error type only; audit events hold counts.
- Model names reach SQL only as bound values (rendered as escaped literals), and the
  migration helper escapes quotes and checks sizes.
- Smart App Control stayed on; PyTorch was not installed in the project.

Details: [SECURITY.md](../SECURITY.md).

## Performance review

Embedding is the slow part: 50–70 ms per chunk on this CPU, in the background job (KI-042).
Search through HNSW takes under a millisecond inside the database at 20,000 vectors. Loading
the model takes under half a second once downloaded. Details:
[PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md).

## Documentation

- **Updated:** TECHNICAL_DECISIONS (TD-070 to TD-074; the pending "CPU vs GPU for
  embeddings" decided), KNOWN_ISSUES (KI-040 to KI-045 new; KI-034 measured and accepted;
  KI-035 fixed), EXPERIMENT_LOG (EXP-E-1), API_DOCUMENTATION (`/embeddings`,
  `embedding_failed`), DATABASE_SCHEMA (indexes, metadata, repository, migration), SECURITY,
  TESTING_REPORT, PERFORMANCE_REPORT, BACKEND_ARCHITECTURE (version 7.0, embedding flow,
  settings), BACKEND_ROADMAP (Phase 7 delivered, Phase 8 preview), CHANGELOG, PROJECT_STATUS,
  README.
- **New:** this report.

## Problems met and how they were solved

| Problem | Root cause | Fix |
|---|---|---|
| sentence-transformers could not run | Smart App Control blocked PyTorch's `torch._C` library (twice) | fastembed on ONNX Runtime, which loaded fine (TD-070); Smart App Control left on |
| A throwaway folder could not be deleted | A safety check stops Claude from deleting folders recursively | Left for the user (KI-045); a new folder was used instead |
| An existing ingestion test failed after embedding was added | The stand-in model gave an all-zero vector for "One. Two." (only common words), which validation rightly refused | The stand-in falls back to one fixed direction per text |
| An empty `KNOWRIX_EMBEDDING_THREADS=` in `.env.example` would fail to parse as a number | Empty strings are not integers | The line is a comment in `.env.example` |
| The `EXPLAIN` test produced invalid SQL | `prefix_with("EXPLAIN")` puts the word after `SELECT` | The query is compiled and sent as `EXPLAIN <query>`, with the vector as pgvector text |
| The planner did not use the HNSW index in the test | With a handful of rows, sorting is cheaper (correct behaviour) | The test disables sorting to prove the index *can* be used (KI-040) |
| Two test files named `test_embeddings.py` | pytest imports test files by base name | The unit test file is `test_embedding_engine.py` |
| An "unreadable newer version" could not be uploaded for a test | Uploads are checked by content and refused (415) | The test marks the document as processing directly |
| The first vector benchmark was too easy | Tight synthetic clusters let IVFFlat find everything with one probe | Re-run with overlapping clusters and with random vectors; the easy run is not used |
| A short test suggested 6 threads were 38% faster | Noise from short runs | A longer, alternating comparison showed no difference; default kept |
| The server without `--reload` reported the database "not ready" | The default Windows event loop does not work with psycopg (KI-011) | Started with `--loop asyncio:SelectorEventLoop` |

## Incomplete or deferred work

| Item | Status |
|---|---|
| Search quality per model (Experiment E part 2) and per chunking setting (D part 2) | Phase 8, with a question set |
| A search endpoint | Phase 8 (`nearest_query` is ready for it) |
| `hnsw.ef_search` tuning | Phase 8 |
| Embedding outside the API process | Phase 15, Celery workers (KI-042) |
| Model download at build time | Phase 19, Docker image (KI-043) |
| Documents processed before Phase 7 | Run the backfill once (KI-044); the development database has none |
| Delete `D:\p7-sandbox` (about 900 MB) and `D:\p7-onnx` (about 140 MB) | The user's action (KI-045) |
| Delete the old `C:\dev\knowrix` copy and `C:\dev\rag-platform` | Clean-up, Open (KI-006, TD-069) |

## Lessons learned

- Check the platform before the library: Smart App Control decided the embedding runtime.
  Testing the heavy dependency in a throwaway environment first meant the project never had
  a blocked package in it.
- A partial expression index lets one table hold vectors of any size while each model still
  gets a fast, fixed-size HNSW index, but only if the query repeats the same expression and
  the planner sees the model name as a literal value. Keeping the index SQL and the search
  expression in one module, with a test comparing them, keeps them in step.
- Benchmarks need realistic data: tight synthetic clusters made a weak index look perfect,
  and random vectors make every index look bad. Both runs are recorded with that caveat.
- Short timing runs on a laptop mislead: a 38% "gain" disappeared in a longer, alternating
  comparison.
- Validation catches problems in test doubles too: the stand-in's zero vector was a real
  edge case that the checks were built to refuse.

## Next

Phase 8 (Dense Retrieval Engine): a search endpoint on top of `nearest_query`, a question set
from the project's own documents, Recall@K, Precision@K, MRR and NDCG@K, and Experiments E
and D part 2.
