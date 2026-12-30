# Known Issues

Bugs, risks and technical debt. Each item has a status: **Open**, **Mitigated** or **Resolved**.

## Environment and risks

### KI-001: Low free disk space

- **Status:** Mitigated (2026-12-20)
- **Detail:** 33.2 GB free on C: on 2026-11-30, 23.7 GB on 2026-12-07 after Docker and the
  PostgreSQL image (Docker now uses about 4 GB: images 2.2 GB, volumes 1.1 GB, build cache
  0.4 GB, stopped containers 0.3 GB), **23.0 GB at the end of Phase 4** (same day), and
  23.1 GB at the end of Phase 5 (2026-12-08), and **21 GB at the end of Phase 6**
  (2026-12-20).
  Uploaded files also go to C: by default (KI-022). PyTorch and ML models (Phase 7) will need
  roughly 10–20 GB more, and Docker's disk does not shrink automatically. Drives D: and E:
  each have 99.9 GB free.
- **Mitigation (2026-12-20):** the project moved to `D:\dev\knowrix` with a fresh virtual
  environment, uv's download cache moved to `D:\uv-cache` (user variable `UV_CACHE_DIR`),
  and Docker Desktop's disk image (7.8 GB) moved to `D:\DockerDesktop` (classic Settings →
  Resources → Advanced → Disk image location; the new Settings layout of Docker Desktop
  4.101 does not show this option). C: went from 21 GB to **28 GB free**; D: has 93 GB.
  See TD-069.
- **Action:** done for Phase 7: embedding models are kept in `backend/.models` (on D: with
  the project, `KNOWRIX_EMBEDDING_CACHE_DIR`), not in Hugging Face's default folder on C:;
  PyTorch was not installed (TD-070). Uploaded files go to D: with the project (KI-022).
  Check C: again at the end of each phase.

### KI-002: Several Python versions installed

- **Status:** Mitigated
- **Detail:** Python 3.12.10, 3.15.1 (uv-managed) and 3.15.2 are installed. The `py` launcher
  defaults to 3.15.
- **Mitigation:** `.python-version` pins 3.12 (repository root and `backend/`); project code
  always runs via `uv run` (TECHNICAL_DECISIONS TD-001, TD-014). On 2026-11-30 the backend
  virtual environment was found on 3.15.1 and rebuilt on the python.org 3.12.10.
- **2026-12-20:** every `uv run` failed with "No Python at
  `...\Programs\Python\Python312\python.exe`". Python 3.12 (and the python.org 3.15) had
  been uninstalled on 2026-12-14 around 10:00 (only empty `Lib` and `Scripts` folders were
  left; the cause is not known). Python 3.10 and the uv-managed 3.15.1 were still there.
  Fixed by reinstalling the same signed python.org build into the same folder
  (`winget install --id Python.Python.3.12 --exact --scope user`, 3.12.10); the virtual
  environment worked again without being rebuilt, and all 221 tests passed. A uv-managed
  Python was not used: Smart App Control blocks its unsigned launcher on this machine.
- **How to check:** `uv run python --version` in `backend` should print `Python 3.12.10`.

### KI-003: Celery does not officially support Windows

- **Status:** Mitigated (by design)
- **Mitigation:** Celery workers run in Linux containers (TD-009).

### KI-004: PostgreSQL full-text ranking is not true BM25

- **Status:** Open, to be investigated in Phase 9 (sparse retrieval)
- **Detail:** `ts_rank` / `ts_rank_cd` do not implement BM25's term-frequency saturation and
  document-length normalisation.
- **Action:** Compare PostgreSQL full-text search with a true BM25 implementation on the golden
  dataset and record the result.

### KI-005: Smart App Control blocks unsigned executables

- **Status:** Mitigated
- **Detail:** Windows Smart App Control blocks unsigned code (os error 4551, "An Application
  Control policy has blocked this file"). Seen twice:
  1. The uv-managed CPython 3.15.1 (its `_ctypes` extension), fixed by TD-014.
  2. The `uvicorn.exe` launcher in `.venv\Scripts`. `pytest.exe` is the same kind of launcher.
  3. Phase 2: `alembic.exe` (launcher); SQLAlchemy 2.1's Cython module `_collections_cy`;
     asyncpg's compiled `pgproto` module.
- **Mitigation:** Run tools as `uv run python -m <tool>` (TD-016). `ruff.exe` is not blocked.
  SQLAlchemy is pinned below 2.1 and psycopg 3 is used instead of asyncpg (TD-025). psycopg's
  binary package and pgvector import fine.
- **Watch for:** New native packages in later phases (PyTorch, sentence-transformers). Test
  their import as soon as they are added.

### KI-006: Old project folder still on disk

- **Status:** Open
- **Detail:** `C:\dev\rag-platform` is the copy from before the rename to Knowrix. It could not be
  renamed while in use, so the repository was re-cloned into `C:\dev\knowrix`.
- **Action:** Delete `C:\dev\rag-platform` once nothing has it open. All work is in
  `C:\dev\knowrix` and on GitHub. Still present on 2026-12-07.

### KI-010: SQLAlchemy held below 2.1

- **Status:** Open (by design)
- **Detail:** `sqlalchemy[asyncio]>=2.0.59,<2.1` because 2.1's compiled extension is blocked by
  Smart App Control (KI-005). 2.0 runs in pure-Python mode (`has_compiled_ext()` is `False`),
  which is slightly slower for large result sets. Not measured yet.
- **Action:** Revisit for the Linux containers (Phase 20), where Smart App Control does not apply.

### KI-011: Async psycopg needs the selector event loop on Windows

- **Status:** Mitigated
- **Detail:** On Windows, Python's default `ProactorEventLoop` cannot run async psycopg.
  `uv run python -m uvicorn app.main:app` **without** `--reload` uses that loop, so every
  database request would fail (readiness reports 503).
- **Mitigation:** Develop with `--reload`, or add `--loop asyncio:SelectorEventLoop`
  (verified 2026-12-06: readiness 200). Alembic and the integration tests select the loop
  themselves (TD-029). Linux is not affected.

### KI-012: Port 8000 is used by another local project

- **Status:** Open (local only)
- **Detail:** A container from another project on this machine publishes port 8000, so the
  Knowrix development server runs on `--port 8001`. That container is not part of Knowrix and
  is never touched.
- **Action:** None for Knowrix. Use `--port 8001` locally.

### KI-013: Smart App Control sometimes blocks psycopg's bundled OpenSSL DLL

- **Status:** Open, watching (seen twice)
- **Detail:** On 2026-12-07 at 15:45, the first test run of the day failed to import psycopg:
  "DLL load failed while importing pq: An Application Control policy has blocked this file".
  The Windows Code Integrity log shows one enforced block (events 3077 and 3033) of
  `libcrypto-3-x64-...dll`, which `psycopg-binary` bundles. The next full run passed (26 of 26),
  and 8 further imports in fresh processes all loaded the binary implementation. No earlier
  block of these files appears in the log.
- **Second time, 2026-12-20 at 15:30:** right after Python 3.12 was reinstalled (KI-002),
  the same file was blocked once (events 3077 and 3033). The next three imports, the full
  test run and the server all loaded it normally. Smart App Control stayed on.
- **Likely cause:** Smart App Control decides from cloud reputation; a slow or failed lookup
  can block an unsigned file that is normally allowed. Not confirmed.
- **Workaround:** Run the command again. If it starts happening regularly, the options are a
  signed system `libpq` (psycopg's pure-Python mode) or running the backend in Docker.
  Linux containers are not affected.
- **How to check:** `Get-WinEvent -LogName "Microsoft-Windows-CodeIntegrity/Operational"` and
  look for event 3077 naming a file in `.venv`.

## Authentication (Backend Phase 3)

### KI-014: Password hashing blocks the event loop

- **Status:** Resolved (2026-12-22, Phase 16): hashing and checking run in a worker thread
  (`hash_password_async`, `verify_password_async`); 16 logins at once left a health check at
  7.8 ms p50 (EXP-L-1)
- **Detail:** Argon2id takes about 80 ms per hash or check on this laptop (measured
  2026-12-07). Register and login run it directly inside `async` code, so while one password
  is checked, the server cannot handle any other request.
- **Fix:** Run hashing in a worker thread (`anyio.to_thread.run_sync`). Do it in Phase 16
  (performance), or earlier if logins become frequent.

### KI-015: No rate limiting on login and registration

- **Status:** Resolved (2026-12-22, Phase 16): 10 per minute per client address for
  registering, logging in and refreshing (TD-088); per account is not counted (KI-075)
- **Detail:** Nothing limits how many passwords one client can try. The slow hash (KI-014)
  and the audit log of failures (`auth.login_failed`) make attacks slower and visible, but do
  not stop them.
- **Fix:** Per-IP and per-account limits, planned with Redis in Phase 16. Until then the API
  must only run on a developer machine.

### KI-016: No way to create an administrator through the app

- **Status:** Resolved (2026-12-22, Phase 14)
- **Detail:** Every new account gets the `user` role. The `administrator` role exists, and
  `require_role("administrator")` works (tested), but only SQL could give it to someone.
- **Fix:** the management command `uv run python -m app.admin grant <email>` (and `revoke`),
  written to the audit log, built with the first administrator feature (evaluation). There is
  deliberately no endpoint for it.

### KI-017: Access tokens stay valid until they expire

- **Status:** Mitigated (by design)
- **Detail:** Logout and refresh-token reuse revoke refresh tokens only. An access token that
  was already issued keeps working until it expires, at most 15 minutes later.
- **Mitigation:** The short lifetime; and disabled accounts are refused immediately, because
  the user is re-read on every request (TD-039).

### KI-018: Old refresh tokens are never deleted

- **Status:** Resolved (2026-12-22, Phase 15)
- **Detail:** Every login and refresh adds a row to `refresh_tokens`; used, revoked and expired
  rows stayed forever.
- **Fix:** workers delete tokens that expired more than a day ago, hourly
  (`app/jobs/cleanup.py`). Revoked tokens that have not expired are kept, because presenting
  one again is how a stolen token is noticed (TD-036). First live run: 7 of 11 rows deleted.

### KI-019: Integration tests need the JWT secret from `backend/.env`

- **Status:** Resolved for CI (2026-12-23, Phase 19): each CI job generates and masks its own
  secret; locally the secret still comes from `backend/.env`
- **Detail:** The integration tests read `backend/.env` (for the database password, and now
  the JWT secret). Without `KNOWRIX_JWT_SECRET_KEY`, `create_app` refuses to start, so those
  tests error instead of running. The fast tests use their own fake key and are not affected.
- **Fix:** CI (Phase 19) must provide both values as secrets.

### KI-020: Registration reveals whether an email has an account

- **Status:** Open (accepted for now)
- **Detail:** Registering an email that is already taken returns 409 "An account with this
  email already exists." Login does not leak this (TD-040), but registration does.
- **Fix:** Revisit if email verification is added: then registration can always answer the
  same way and send an email instead.

## Documents and uploads (Backend Phase 4)

### KI-021: Unused files are never cleaned up

- **Status:** Resolved (2026-12-22, Phase 15)
- **Detail:** By design (TD-047), failures leave an unused file rather than a missing one:
  a file whose removal fails after a delete, or a file saved just before the process crashed
  and before its row was committed, stays in the upload folder with no row pointing to it.
- **Fix:** workers compare the folder with `document_versions.storage_path` hourly and delete
  files no version uses. Only files with the app's own names (`<uuid>/<32 hex>.<ext>`) and
  older than a day are considered, so a file whose upload is still being committed, or anything
  put in the folder by hand, is never touched. Tested; the live run kept the one file in use.

### KI-022: No storage quota per user

- **Status:** Resolved (2026-12-22, Phase 16): `KNOWRIX_STORAGE_QUOTA_BYTES` (1 GB, every
  version counts); over it, uploads get 422 `quota_exceeded`
- **Detail:** Each file is limited to 25 MB, but nothing limits how many files a user uploads.
  The default upload folder (`backend/uploads`) was on C:, which has little free space
  (KI-001); since the move on 2026-12-20 it is on D: with the project (TD-069).
- **Fix:** Per-user quotas with the rate limits in Phase 16. Locally, `KNOWRIX_UPLOAD_DIR` can
  point to another drive (for example `D:\knowrix-uploads`).

### KI-023: Uploaded files are type-checked, not scanned

- **Status:** Open (accepted for now)
- **Detail:** The content check proves the type (TD-043), not that a file is harmless: a PDF can
  still contain malicious content, and an HTML file can contain scripts. Today no endpoint
  sends a stored file back, so nothing is opened or shown in a browser.
- **Fix:** Before any download endpoint exists, serve files with
  `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`. Malware scanning is
  considered in Phase 18 (security testing).

### KI-024: DOCX files are ZIP archives that could expand enormously

- **Status:** Resolved (Backend Phase 5, 2026-12-08)
- **Detail:** Phase 4 only read a DOCX file's list of contents. Phase 5 opens DOCX files to
  read their text, so a "ZIP bomb" (a small file that expands to gigabytes) became possible.
- **Fix:** before opening, the parser checks the ZIP directory: at most 5000 entries and
  200 MB of declared uncompressed data, otherwise the job fails with `too_large`
  (TECHNICAL_DECISIONS TD-053). Covered by `test_word_file_that_expands_too_much_is_refused`
  and `test_word_file_with_too_many_parts_is_refused`.

## Ingestion (Backend Phase 5)

### KI-025: Processing stops when the server restarts

- **Status:** Resolved (2026-12-22, Phase 15) for the Celery backend
- **Detail:** documents were processed inside the server process (TD-055). Stopping the
  server, a crash, or `--reload` after a file is saved ended any processing in progress.
- **Fix:** processing runs in Celery workers (TD-086); restarting the API stops nothing. A
  worker that dies mid-job is noticed by its stopped heartbeat and the job is taken over
  (checked live: a worker killed while embedding; the next one finished the job, try 2). The
  inline backend still behaves as before (TD-056).

### KI-026: Startup recovery assumes one server process

- **Status:** Resolved (2026-12-22, Phase 15) for the Celery backend
- **Detail:** with several server processes, one process starting would have marked jobs that
  another was still running as failed.
- **Fix:** with Celery the API does no startup recovery; workers own their jobs, with
  heartbeats, and the sweep only takes over jobs whose heartbeat stopped. The inline backend
  still needs a single server process.

### KI-027: Parsing large files slows other requests

- **Status:** Open
- **Detail:** parsing runs in a worker thread, so the event loop is not blocked, but it is
  Python work that holds the interpreter lock: a large PDF (about 7 s for 100 dense pages,
  PERFORMANCE_REPORT) slows other requests while it runs. The whole file is also loaded into
  memory (at most 25 MB by default), and several uploads at once are parsed at the same time
  in the same process.
- **Status update (Phase 15):** with the Celery backend parsing runs in the worker, not in
  the API process; the worker's own jobs still share its CPU (`KNOWRIX_WORKER_CONCURRENCY`).
- **Fix:** measure parsing under load on real files on the production hardware (Phase 20);
  Phase 16 measured searches and answers, not uploads.

### KI-028: Documents uploaded before Phase 5 have no processing job

- **Status:** Open (development data only)
- **Detail:** documents uploaded in Phase 4 stay `uploaded`, because no job was created for
  them. The development database has one such test document.
- **Fix:** `POST /api/v1/documents/{id}/process` creates the job and processes it (TD-059).

### KI-029: Scanned pages are not read (no OCR)

- **Status:** Open (accepted: the user's decision, TD-054)
- **Detail:** pages that are pictures have no text. They are listed in `pages_without_text`
  with `needs_ocr`; a PDF made only of such pages fails with `needs_ocr`. Images inside DOCX
  and HTML files are also not read.
- **Fix:** OCR in the Linux containers (Tesseract or similar), in a later phase, so nothing
  native is installed on Windows.

### KI-030: PDF layout rules are heuristics

- **Status:** Open
- **Detail:** headings are found by font size, paragraphs by gaps, tables by ruled lines, and
  headers and footers by repetition (TD-052). Multi-column pages may be read across the
  columns; tables without lines become paragraphs; headings in the body font size become
  paragraphs; a header that appears on fewer than half of the pages is kept.
- **Fix:** measure on real documents when the evaluation data set exists (Phase 14); adjust
  the rules or consider a layout model then.

### KI-031: Markdown emphasis and list markers stay in the text

- **Status:** Open (low impact)
- **Detail:** the Markdown reader turns links and images into their text, but keeps `**bold**`,
  `_italic_` and list markers (`- item`) as written. Found in the Phase 5 manual check.
  Search still finds the words; only the stored text is less clean.
- **Phase 6:** left as it is. Chunks must be exact slices of the stored text (TD-060), so
  cleaning has to happen when the text is read, not when it is chunked.
- **Fix:** strip emphasis and list markers in the Markdown reader if retrieval measurements
  (Phase 8) show that it matters.

### KI-032: A processing job has no time limit

- **Status:** Mitigated (2026-12-23, Phase 20): a document job is stopped after
  `KNOWRIX_JOB_TIME_LIMIT_SECONDS` (15 minutes) and fails with a clear message. Python cannot
  kill the parsing thread, so it keeps running until it finishes and its result is discarded
- **Detail:** the page limit, the 25 MB upload limit and the DOCX size check bound the work,
  but nothing stops a single parse that runs unusually long (for example a PDF crafted to be
  slow to analyse). It would keep one worker thread busy until it finishes.
- **Fix:** a time limit per job in separate worker processes, where a stuck parse can be
  stopped safely; a thread cannot be. **Not done in Phase 15:** Celery's time limits need
  signals that Windows lacks, and the worker runs jobs in threads (KI-071). A stuck job keeps
  its heartbeat going, so it is not taken over either; an administrator sees it in
  `GET /jobs/workers` (`active_tasks`) and can restart the worker.

## Chunking (Backend Phase 6)

### KI-033: Real overlap is much smaller than the configured overlap

- **Status:** Open (by design, measured)
- **Detail:** overlap repeats whole units (sentences, lines, rows), never half of one
  (TD-061). When the last sentence of a chunk is bigger than `chunk_overlap_tokens`, the
  next chunk starts with no overlap at all. In Experiment D (overlap set to 12.5% of the
  size), the extra text from overlap was 0.5–10% for the recursive, sentence and semantic
  strategies and only 1.2–1.6% for recursive with metadata-awareness (EXP-D-1). Fixed-size
  chunks overlap by whole tokens and reach 12–14% without metadata-awareness; with it, short
  sections leave little to overlap (1.4–6.7%).
- **Fix:** decide with retrieval measurements (Phase 8) whether overlap helps at all; if it
  does, allow cutting the overlap inside a sentence (at a word) when no whole sentence fits.

### KI-034: Token counts are approximate

- **Status:** Accepted (measured in Phase 7)
- **Detail:** chunk sizes use `approximate-v1` (TD-063), not the embedding model's own
  tokenizer. **Measured (EXP-E-1, 399 chunks):** the four tested models' tokenizers count
  4.4% fewer tokens in total than the estimate (ratio 0.956), so a "512-token" chunk is
  about 490 real tokens and fits the model. Only 2 of 399 chunks (0.5%) exceed bge-small's
  512-token limit. Non-English text was not measured (the corpus is English).
- **Decision:** keep the approximate counter for chunking. Using the model's tokenizer would
  make chunking depend on the model (a model change would re-chunk every document) for a 4%
  difference. Each processing run now counts with the model's own tokenizer how many chunks
  were too long (`embedding.truncated`, see KI-041).

### KI-035: Semantic chunking uses a stand-in embedder

- **Status:** Fixed in Phase 7: semantic chunking and its preview use the real embedding
  model (TD-073). Experiment D's semantic rows are still from the stand-in; they will be
  measured again with search quality in Phase 8 (EXP-D part 2).
- **Detail:** the semantic strategy finds topic changes with `HashingEmbedder`, a bag of words
  (TD-065). It reacts to changed vocabulary, not changed meaning: two sentences about the same
  thing in different words look unrelated. Its Experiment D numbers describe this stand-in,
  not real semantic chunking.
- **Fix:** use the real embedding model in Phase 7 and run Experiment D again.

### KI-036: The preview chunks in the API process

- **Status:** Mitigated (2026-12-22, Phase 16): 20 previews per minute per user (TD-088); the
  work itself still runs in the API process
- **Detail:** `POST /documents/{id}/chunks/preview` chunks the whole document again in a
  worker thread of the API server (TD-068). It is fast (the 74,000-token test corpus takes
  0.1–0.5 s with any strategy, EXP-D-1) and bounded by the page and upload limits, but many
  previews at once would slow other requests; before Phase 16 nothing limited them (KI-015 covered
  login; none of the API is limited).
- **Fix:** rate limiting with Redis (Phase 16); move CPU work to workers (Phase 15) if measurements show
  it is needed.

### KI-037: Documents processed before Phase 6 have no chunks

- **Status:** Open (development data only)
- **Detail:** chunks are made while processing (TD-067). Documents that were `ready` before
  Phase 6 answer `GET /chunks` with `total: 0` and `chunking: null`.
- **Fix:** process them again with `POST /api/v1/documents/{id}/process` (this also embeds
  them). Phase 7 kept the approximate token counter (KI-034), so documents chunked since
  Phase 6 need no reprocessing.

### KI-038: Metadata-aware chunking makes many small chunks from short sections

- **Status:** Open, measure in Phase 8
- **Detail:** a chunk never mixes sections (TD-062), so a short section becomes a small chunk.
  On the project's own documents, 28% of chunks are under a quarter of the size at 512 tokens
  and 68% at 1024 (EXP-D-1). Small chunks may carry too little context for good retrieval,
  or may be exactly what makes it precise; that is not measured yet.
- **Fix:** compare in Phase 8 (Recall@K, MRR) against merging neighbouring small sections or
  adding the section path to each chunk's text.

### KI-039: `--reload` also watches the `.venv` folder

- **Status:** Open (low impact)
- **Detail:** `uvicorn --reload` watches the whole `backend` folder, including `.venv`. On
  2026-12-20 a change inside `.venv` (most likely Windows or the antivirus touching a file
  after the Python reinstall) restarted the server once, right after it started.
- **Fix:** if it happens again, start the server with `--reload-dir app` so only the
  application code is watched.

## Embeddings (Backend Phase 7)

### KI-040: The vector index is skipped while there are few vectors

- **Status:** Accepted
- **Detail:** with only a few hundred vectors, PostgreSQL rightly finds it cheaper to compute
  every distance and sort than to use the HNSW index. The index is used once there are enough
  rows; the test forces it (`enable_sort = off`) to prove the query can use it.
- **Fix:** none needed; Phase 8 measures search latency on a larger corpus.

### KI-041: Text beyond the model's input limit is not seen by the model

- **Status:** Accepted
- **Detail:** bge-small reads at most 512 tokens; a longer chunk is embedded from its
  beginning only. Default chunks are 512 *approximate* tokens, about 490 real ones (KI-034),
  so this is rare (2 of 399 chunks in EXP-E-1). A larger `KNOWRIX_CHUNK_SIZE_TOKENS` makes it
  common. Each version records how many chunks were affected (`embedding.truncated`, shown by
  `GET /documents/{id}/embeddings`), and processing logs the count.
- **Fix:** keep chunks at or below the model's limit; Phase 8 may cap the chunk size at the
  model's limit.

### KI-042: The embedding model runs inside the API process

- **Status:** Resolved (2026-12-22, Phase 15) for processing; the API still loads the model
  for search and answers (questions must be embedded)
- **Detail:** the model was loaded in the API process (about 150 MB of memory for bge-small)
  and embeds in the worker thread of the background job. Embedding a large document uses
  the CPU for seconds to minutes (14–19 chunks of about 230 tokens per second, EXP-E-1), slowing other
  requests. Two server processes would each load the model.
- **Fix:** Phase 15 moved processing, and with it embedding documents, to Celery workers.
  Each worker process loads its own copy of the model (about 150 MB).

### KI-043: The model is downloaded on first use

- **Status:** Resolved for production (2026-12-23, Phase 20): the image contains the models,
  checked against pinned checksums. Development still downloads on first use
- **Detail:** the first document processed after installing needs the model from Hugging
  Face (67 MB for bge-small, into `backend/.models`). Without network access that document
  fails with `embedding_failed`; process it again once online. Tests never download (they use
  the stand-in model; the one real-model test skips if the files are missing).
- **Fix:** Phase 19 (Docker) downloads the model while building the image.

### KI-044: Documents processed before Phase 7 have no vectors

- **Status:** Open (one action; the development database has no such document today)
- **Detail:** ready documents processed before Phase 7 have chunks but no vectors, so search
  will not find them. `GET /documents/{id}/embeddings` shows `complete: false`.
- **Fix:** run `uv run python -m app.embeddings.backfill` once (or process them again).

### KI-045: The runtime test environments are left on D:

- **Status:** Open (the user's action)
- **Detail:** the throwaway environments used to test the embedding runtimes (TD-070),
  `D:\p7-sandbox` (sentence-transformers and PyTorch, about 900 MB) and `D:\p7-onnx`
  (fastembed, about 140 MB), could not be deleted by Claude (a safety check stops it from
  deleting folders recursively). Nothing uses them.
- **Fix:** delete both folders in File Explorer.

## Retrieval (Backend Phase 8)

### KI-046: The retrieval question set is small and written by the builder

- **Status:** Open
- **Detail:** the 45 questions (TD-076) were written by Claude, who also wrote the documents
  and the system, about one corpus: 23 English Markdown files of technical documentation.
  The questions are paraphrased, but the author knew where the answers were, so they may be
  easier than real users' questions. Evidence passages were found by searching key terms; a
  passage answering in other words may be missing, which can only lower the scores.
  45 questions give coarse numbers: one question is 2.2 percentage points of Recall, so
  differences of a few points between configurations are within noise.
  Phase 9 added a second set by the same author, 25 keyword questions
  (`knowrix_keywords_v1.json`, 35 passages), each containing the exact term it asks about:
  it shows where keyword search wins, and is equally small.
- **Fix:** Phase 14 built the versioned datasets and the comparison with intervals, which
  showed how coarse 70 questions are (EXP-K-1, KI-070). More questions, other file types (PDF,
  Word, HTML) and questions by another author are still to be written; with the API key,
  generated questions are an option.

### KI-047: Search scores are not calibrated

- **Status:** Accepted
- **Detail:** `score` is cosine similarity. It orders results for one question, but the same
  value does not mean the same relevance for another question or another model (bge models
  give most chunks 0.4–0.9). `min_score` is therefore optional and unset by default; the
  service never decides from the score alone that nothing relevant exists.
- **Fix:** abstention (Phase 13) is decided with measured thresholds on the evaluation set,
  after reranking (Phase 11), whose scores separate better.

### KI-048: Keyword search time grows with the number of matched chunks

- **Status:** Open (measured; fine at the current size)
- **Detail:** BM25 is computed in SQL from the stored word lists (TD-079), so every chunk
  containing any of the question's words is read. Natural questions contain common words
  ("use", "old"), which match about half of all chunks. Measured on copies of the docs corpus
  (PERFORMANCE_REPORT, Phase 9): p50 10 ms at 451 chunks, 96 ms at 4,510, 435 ms at 22,550
  chunks searchable by one user. Dense search stays fast (HNSW).
- **Fix (Phase 19):** a real inverted index with term frequencies (a BM25 extension
  such as ParadeDB `pg_search` in the project's own database image, Phase 19), or leaving
  very common words out of the candidate search (scoring them only for chunks found by rarer
  words), measured against the current results on both question sets.

### KI-049: Very short chunks are favoured by BM25's length normalisation

- **Status:** Accepted
- **Detail:** with b = 0.75, a chunk of a few tokens containing a question word scores high:
  a test with 40-token chunks ranked a heading-only chunk ("Holidays") above the chunk with
  the rarer word. With the default chunking only 1 of 451 corpus chunks is under 10 tokens
  and 8 under 30, so the effect on EXP-A-1 is small.
- **Fix:** if tiny chunks become common (other documents, smaller chunk sizes), merge them
  in chunking or lower `KNOWRIX_SEARCH_BM25_B`, measured on the question sets.

### KI-050: Keyword search is tuned for English

- **Status:** Accepted
- **Detail:** the `english` configuration stems and drops English stop words; text in other
  languages is matched word for word only. Codes are split oddly by the parser (`TD-075` →
  `td`, `-075`): the whole-identifier words fix exact codes, but "TD 075" written with a space
  does not match `TD-075`.
- **Fix:** a per-document language and configuration if documents in other languages
  arrive (needs a migration; the master instruction asks for English first).

## Hybrid retrieval (Backend Phase 10)

### KI-051: Hybrid search puts the best answer first less often than the better retriever

- **Status:** Open, until reranking (Phase 11)
- **Detail:** fusion finds more evidence in the top 10 (recall@10 0.888 against 0.800 for
  dense) but on each question set its MRR is below the retriever that suits that set:
  paraphrased 0.594 against dense 0.622, keywords 0.690 against sparse 0.846. RRF rewards
  chunks both retrievers like, and the single best match of one retriever can drop a few
  places.
- **Fix:** a cross-encoder reranker over the fused candidates (Phase 11), measured on both
  question sets.

### KI-052: A hybrid search uses two database connections and costs about as much as both

- **Status:** Accepted. Measured under load in Phase 16: four concurrent clients, no pool waits
  or errors (EXP-L-1); size the pool for about three connections per concurrent search
- **Detail:** dense and sparse run concurrently in two sessions, so a hybrid search holds two
  pooled connections for ~30 ms (pool: 5 + 10). Running together, each retriever slows down
  (same event loop, CPU and database): measured 26–32 ms p50 for hybrid against 18–20 ms
  (dense) and 14–18 ms (sparse) alone; sequentially they would take 32–38 ms.
- **Fix:** watch pool waits under load (Phase 16); keyword search speed (KI-048) dominates on
  large corpora.

### KI-053: Dense results can differ slightly between index builds

- **Status:** Accepted (expected of approximate search)
- **Detail:** HNSW is approximate, and the index is built in the order chunks arrive, which
  changes from upload to upload. Two runs of the same evaluation differed by one question's
  rank in hybrid search (MRR 0.598 against 0.594 on the paraphrased set). Exact and HNSW
  dense search still gave identical metrics in each run.
- **Fix:** none needed; differences under 0.01 between runs are not treated as real.

## Reranking (Backend Phase 11)

### KI-054: Reranking costs about 0.35–0.4 s per search on this CPU

- **Status:** Accepted. Under load (Phase 16, EXP-L-1) it limits reranked searches and answers
  to about 2.2–2.5 per second on this laptop, whatever the concurrency; repeated questions are
  now served from the cache in about 20 ms
- **Detail:** the cross-encoder runs once per candidate: about 35 ms each for the int8
  MiniLM-L-6 on the development laptop (all threads), so 10 candidates take ~0.37 s and the
  whole retrieve call 389 ms p50, against 31 ms for hybrid search. Larger models were 3× to
  20× slower (EXP-C-1). The model runs in the API process (like the embedding model, KI-042),
  so concurrent searches share the CPU.
- **Fix:** measure on the production hardware (Phase 20) and under load (Phase 16); a faster
  CPU or fewer candidates lowers it, a bigger budget allows MiniLM-L-12. Phase 15 moved
  document processing to workers; reranking stays in the API because it is part of answering
  a request.

### KI-055: Experiment models take about 2.5 GB in `backend/.models/`

- **Status:** Open (the user's clean-up; Claude may not delete folders)
- **Detail:** Experiments E and C downloaded models that are not used: bge-reranker-base
  (1,077 MB), bge-reranker-v2-m3 (561 MB, partial), MiniLM-L-12 (161 MB), jina-reranker tiny
  and turbo (274 MB), bge-base-en (208 MB), snowflake-arctic-embed-s (128 MB), all-MiniLM-L6
  (87 MB). In use: `models--Qdrant--bge-small-en-v1.5-onnx-Q` (64 MB) and
  `models--Xenova--ms-marco-MiniLM-L-6-v2` (110 MB). The folder is ignored by Git.
- **Fix:** delete the unused `models--…` folders in `D:\dev\knowrix\backend\.models`
  (they download again if an experiment is rerun).

### KI-056: Reranker scores are not calibrated either

- **Status:** Fixed for answers (Phase 13, TD-084): cut-offs measured in EXP-J-1. Search results
  are still never dropped by score.
- **Detail:** the ms-marco models give unbounded scores (here +3.1 for the answer, −11.4 for
  an unrelated chunk). They separate relevant from irrelevant better than search scores, but
  no threshold has been measured, so no result is dropped by score.
- **Fix:** abstention (Phase 13) measures a threshold on the reranker score with the
  question sets (KI-047).

## Answers (Backend Phase 12)

### KI-057: Answers from the real model have not been checked yet

- **Status:** Open (waiting for the user's API key)
- **Detail:** everything was built and tested with the stand-in model: 13 unit and 7
  end-to-end tests, a live check, and the Claude provider against a stub that imitates the
  SDK's stream. No request has reached Claude: answer quality, real citations, latency, tokens
  and cost per answer are unmeasured, and so is Experiment I (context budgets).
- **Fix:** once the key is in `backend/.env` (`backend/scripts/set_anthropic_key.ps1`), run one
  answer, report the cost, then Experiment I on both question sets within a budget the user
  approves.

### KI-058: Follow-up questions are searched on their own words

- **Status:** Open
- **Detail:** the model sees the last three exchanges, but retrieval uses only the new
  question, so "and who approves them?" searches for "approves" without "holidays".
- **Fix:** rewrite follow-ups into stand-alone questions before searching (a short model call
  or the earlier question added). The evaluation backend can measure it once a set of
  follow-up questions exists (not written in Phase 14).

### KI-059: "Not found" is recognised by a fixed sentence

- **Status:** Fixed (Phase 13, TD-084): a differently worded refusal has no valid citation, so
  it is withheld as `no_valid_citations`
- **Detail:** the prompt gives the model an exact sentence for "the documents do not answer
  this"; the checker looks for it at the start of the answer. A differently worded refusal is
  classed by its citations instead (usually `unverified`).
- **Fix:** Phase 13 adds measured abstention (reranker-score threshold, citation coverage).

### KI-060: A failed answer leaves an empty conversation

- **Status:** Accepted
- **Detail:** a new conversation is created before the model is called (streamed answers need
  its ID first); if the model then fails, the conversation stays, with no messages.
- **Fix:** none needed now; a clean-up of empty conversations can come with deletion
  endpoints.

### KI-061: Prices are a manual list

- **Status:** Accepted
- **Detail:** `KNOWRIX_LLM_PRICES` holds Anthropic's prices as cached on 2026-11-03 (Opus 5.5
  $4 / $20 per million input / output tokens, cache reads $0.20). Recorded costs are only as
  right as that list; a model missing from it records no cost.
- **Fix:** update the setting when prices change; Phase 17 (monitoring) can compare with the
  Console's usage reports.

## Evidence and abstention (Backend Phase 13)

### KI-062: Abstention cut-offs come from one small set of questions

- **Status:** Open
- **Detail:** −4 and −1 were chosen on 100 questions about one set of documents (Knowrix's own
  docs), all written by Claude. On those questions they stop 26 of 30 unanswerable questions
  and wrongly stop 3 of 67 answerable ones; on held-out questions 83% and 6%. Other documents
  can behave differently. The four that slip through use words the documents contain ("Which
  version of Redis…"), or score high; there the model's own "not found" and the citation check
  are the remaining safeguards, not yet measured with the real model (KI-057).
- **Fix:** more questions on other documents and real answers; the cut-offs are settings.
  Phase 14 made re-measuring them one answer run (abstention accuracy and the withheld counts
  per run); the new questions are not written yet (KI-070).

### KI-063: The conflict check misses some conflicts and raises some false alarms

- **Status:** Accepted
- **Detail:** it flags 7 of 67 answers on the project's own documents, mostly measurements from
  different phases that do not contradict each other. It found 8 of 12 hand-written
  contradictions; it misses different units (2 years / 12 months), opposites ("open" /
  "closed"), names, and sentences worded very differently. Hence the wording "may disagree".
- **Fix:** Claude is also asked to point out disagreements (unmeasured until the key exists); a
  language inference model could replace the rules if a measurement shows the need (the
  evaluation backend does not score conflicts yet).

### KI-064: Streamed text can be withdrawn at the end

- **Status:** Accepted
- **Detail:** an answer can only be checked once it is complete. While streaming, the reader may
  see text that the final `done` event replaces with "not found" (`no_valid_citations`).
- **Fix:** clients must show the `done` event's `answer` as the final text; the frontend will.

### KI-065: Questions in other languages than English are likely to be withheld

- **Status:** Open
- **Detail:** the embedding model, the reranker, keyword search and the word check are made for
  English. A question in another language should score low even when a document answers it.
  Not measured.
- **Fix:** multilingual models with their own cut-offs, if other languages are needed.

### KI-066: The judge has never been run with the real model

- **Status:** Open
- **Detail:** faithfulness, answer relevance and citation support (`judge-v1`) were built and
  tested with a stub of the SDK and a word-overlap stand-in only. How well Claude's verdicts
  agree with a careful human reading, and what judging costs per answer, are unknown. A judge
  can also favour answers from its own model family.
- **Fix:** with the API key: judge a sample of answers, read the verdicts, and record the cost
  (part of Experiment I, KI-057).

### KI-067: Citation correctness undercounts

- **Status:** Accepted
- **Detail:** a citation counts as correct only if it quotes a passage marked as evidence. The
  evidence was marked by searching for the answer's key terms, so a passage that answers in
  other words is missing and its citation counts as wrong. The metric is a lower bound;
  `citation_support` (the judge) checks the citation itself.
- **Fix:** add evidence passages when result details show correct but unmarked citations.

### KI-068: Evaluation runs run inside the API process, one at a time

- **Status:** Resolved (2026-12-22, Phase 15) for the Celery backend: runs go to the
  `evaluation` queue and a worker, and a run whose worker stops is closed by the sweep
- **Detail:** a run was a background task of the server, like document processing (KI-025):
  it shares the CPU with requests (a reranked retrieval run took 53 s for 100 questions), and a
  restart ends it (it is then marked failed at startup; measured questions are kept). Only one
  run may be queued or running, so runs cannot slow each other down.
- **Fix:** done in Phase 15 (TD-086).

### KI-069: A run's code version misses uncommitted changes, and limits can be passed

- **Status:** Accepted
- **Detail:** `config.code.commit` is the checked-out commit; changes not yet committed are
  not noticed (EXP-K-1 ran on the working tree before its code was committed, so its runs
  name the previous commit). The spending limit can be passed by about one question's cost:
  the first question runs alone to learn the cost, then questions start while the average says
  they fit.
- **Fix:** commit before benchmark runs that are meant to be kept; set the limit with that
  margin in mind.

### KI-070: 70 answerable questions detect only large differences

- **Status:** Open
- **Detail:** with the paired bootstrap, a change in a mean must be roughly ±0.06 to ±0.12 (by
  metric) before it is told apart from noise. EXP-K-1 found that reranking's MRR gain
  (+0.04, the basis of TD-082) is within that noise; its gains in the top 3 are not. Earlier
  decisions taken on smaller differences (some fusion and chunking choices) may not hold on
  new questions.
- **Fix:** more questions, written by someone other than the author of the documents, before
  the next tuning decisions; the comparison endpoint now shows the interval for every claim.

### KI-071: Celery on Windows: thread pool, no time limits

- **Status:** Accepted
- **Detail:** Celery's default `prefork` pool does not run on Windows, so the worker uses the
  `threads` pool (`solo` also works). Jobs of one worker share one process: a crash takes all
  its running jobs down (they are taken over after the lease), and Python's interpreter lock
  limits how much parsing runs truly in parallel. Hard and soft time limits are not available
  (KI-032).
- **Fix:** on Linux (Phase 20 hosting) the `prefork` pool and time limits become available;
  more worker processes can be started on any system.

### KI-072: The first retry wait and the lease are fixed numbers

- **Status:** Accepted
- **Detail:** a job silent for 120 s is taken over, so a worker that stops costs up to two
  minutes plus the sweep interval before its job runs again (82 s in the live check with a
  30 s lease). A job whose single step blocks the event loop longer than the lease would look
  abandoned; every slow step runs in a thread, so the heartbeat keeps going, but a very slow
  database could delay it. Retries wait 30 s and 2 min, which suits a model that failed to
  load, not an outage of hours (the job is dead-lettered, then started again by hand).
- **Fix:** tune `KNOWRIX_JOB_*` from Phase 17 monitoring.

### KI-073: Sending a job waits for Redis when Redis is down

- **Status:** Accepted
- **Detail:** an upload while Redis is unreachable still succeeds (the job stays queued and is
  sent by the sweep later), but the request waits for the send to give up: 2.8 s measured
  after shortening the timeouts (8.8 s before).
- **Fix:** none needed for now; readiness reports the queue as down, so a load balancer can
  route around such an instance.

### KI-074: The inline backend does not retry

- **Status:** Accepted
- **Detail:** with `KNOWRIX_TASK_BACKEND=inline` (tests, trials) a temporary failure fails the
  job at once (and dead-letters it), as before Phase 15, because nothing can wait for a later
  try inside the API.
- **Fix:** use the Celery backend wherever reliability matters (it is the default).

### KI-075: Rate limits: fixed windows, per address, let through without Redis

- **Status:** Accepted
- **Detail:** a client can make up to twice a limit around the boundary of two windows. Sign-in
  is limited per client address, so many addresses can still guess one account's password
  (the slow hash and the audit log remain). Behind a proxy every client has the proxy's address
  until the proxy passes the real one (Phase 20). If Redis is down the limits are not applied.
- **Fix:** per-account sign-in limits and a sliding window if attacks are seen; limits at the
  reverse proxy in Phase 20.

### KI-076: A cache miss costs 5–10 ms on the fast searches

- **Status:** Accepted
- **Detail:** a miss makes up to four Redis round trips (rate limit, question vector, result,
  each about 1.1 ms through Docker Desktop's network on Windows) and the documents'
  fingerprint query (about 1 ms). Dense search went from 32 to 42 ms at the median for a new
  question (EXP-L-1); reranked search and answers show no difference.
- **Fix:** none needed now; on Linux hosting a local Redis round trip is far shorter.

### KI-077: The cache holds document text and answers in Redis

- **Status:** Accepted
- **Detail:** cached results contain chunk text, and cached answers the answer, for up to 10
  minutes and an hour. Redis listens only on 127.0.0.1 with a password (TD-086) but keeps data
  unencrypted in memory and in its append-only file (`redis-data` volume), like PostgreSQL's
  data on the same machine. Deleting a document makes its cached results unreachable at once;
  they disappear when they expire.
- **Fix:** `KNOWRIX_CACHE_BACKEND=none` where that is not acceptable; encrypted volumes and TLS
  for a hosted Redis in Phase 20.

### KI-078: Spending and cost figures depend on the price list

- **Status:** Accepted
- **Detail:** the daily spending limit sums `messages.cost_usd`, computed from
  `KNOWRIX_LLM_PRICES` (KI-061). A model missing from the list records no cost, so it is not
  limited by spending (still by the rate limit). Costs per query in EXP-L-1 price the
  stand-in's token counts: an estimate.
- **Fix:** keep the price list current; measure real costs with the API key.

### KI-079: Grafana cannot read traces from Jaeger 2.23

- **Status:** Accepted
- **Detail:** Grafana's Jaeger data source calls Jaeger's older query API (`/api/services`),
  which Jaeger 2.23 removed (only `/api/v3/...` answers). Traces are viewed in Jaeger's own
  interface (http://127.0.0.1:16686, search by the `X-Trace-ID` of a response); the dashboard
  links to it.
- **Fix:** Grafana Tempo instead of Jaeger, or a Grafana version whose Jaeger data source uses
  the v3 API.

### KI-080: Traces and metrics are local and short-lived

- **Status:** Accepted
- **Detail:** Jaeger keeps traces in memory (lost when the container restarts); Prometheus keeps
  15 days. Logs stay in each process's output (no log store such as Loki). Alerts are shown in
  Prometheus but sent nowhere (no Alertmanager).
- **Fix:** durable storage, log shipping and alert notifications with the hosting (Phase 20).

### KI-081: Metrics and OTLP endpoints are unauthenticated locally

- **Status:** Accepted (development). In production `/metrics` is off unless
  `KNOWRIX_METRICS_TOKEN` is set (the settings refuse it otherwise), the OTLP receivers are on
  the internal network, and the monitoring interfaces listen on 127.0.0.1 only
- **Detail:** `GET /metrics` is open unless `KNOWRIX_METRICS_TOKEN` is set; Jaeger's and
  Prometheus's receivers accept data from anyone who can reach 127.0.0.1. Metrics hold counts
  and timings, never content. Fine on one machine, not on a network.
- **Fix:** set the token and put receivers behind TLS and authentication when hosted (Phase 20).

### KI-082: Instrumentation costs a few milliseconds per request

- **Status:** Accepted
- **Detail:** spans and metrics are recorded for every request and database query; exporting
  them added about 2–7 ms per request on the fast searches and nothing measurable on reranked
  search and answers (PERFORMANCE_REPORT, Phase 17). The test suite takes about 15% longer.
- **Fix:** sample traces (for example 10%) if request rates grow; the SDK supports it.

### KI-083: A library deprecation warning is ignored in tests

- **Status:** Accepted
- **Detail:** FastAPI's telemetry module imports `opentelemetry._logs`, deprecated in
  OpenTelemetry 1.46. The suite turns warnings into errors, so this one warning is ignored by
  its exact text (`pyproject.toml`).
- **Fix:** remove the filter once FastAPI imports the new module.

### KI-084: Pillow 13.0.0 has a published flaw without a fix yet

- **Status:** Accepted (not reachable)
- **Detail:** `pip-audit` (2026-12-23) reports CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9): Pillow's
  ImageMath can crash on an integer division with a crafted TIFF image. Pillow is installed only
  as a dependency of pdfplumber and fastembed; Knowrix never calls ImageMath and refuses image
  uploads, so the flaw cannot be triggered through the API.
- **Fix:** upgrade Pillow when a fixed release appears; Phase 19 runs `pip-audit` in CI.

### KI-085: A statement timeout can stop a very large query

- **Status:** Accepted
- **Detail:** every SQL statement of the app stops after 60 s (`KNOWRIX_DATABASE_STATEMENT_TIMEOUT_SECONDS`).
  Nothing the app runs today comes near it (search queries take milliseconds), but a backfill or
  an evaluation over a much larger corpus could. Migrations use their own connection and are
  not affected.
- **Fix:** raise the setting for such work, or give long jobs their own session setting.

### KI-086: CI runs on Linux; development is on Windows

- **Status:** Accepted
- **Detail:** CI runs on GitHub's Ubuntu machines, the development laptop on Windows: Windows-only
  behaviour (Smart App Control, the selector event loop, Docker Desktop's network, Celery's
  thread pool) is checked only locally. The evaluation baseline was made on Windows; the models'
  scores can differ in the last decimals between systems. The gate's tolerance (0.02, and a
  clear interval) absorbs that.
- **Fix:** none needed; if the gate ever fails on CI only, write the baseline from the CI
  artifact (`gate-results.json`).

### KI-087: Merging is not yet blocked by failing checks

- **Status:** Resolved (2026-12-23): with the user's approval, branch protection on `main`
  requires the CI checks (six at first; eight since Frontend Phase 1, adding "Frontend" and
  "Production image and smoke test", also approved by the user), applies to administrators too, keeps review conversations open
  until resolved, and forbids force pushes and deletion. Every change now goes through a pull
  request
- **Detail:** CI runs on every pull request, but GitHub lets a pull request be merged (or `main`
  be pushed) even when checks fail until branch protection requires them. Only the repository
  owner can turn that on.
- **Fix:** GitHub → Settings → Branches → a rule for `main` requiring the CI checks (Lint and
  format, Unit tests, Integration tests (1) and (2), Coverage, Dependency audit), or let Claude
  set it through the GitHub API with the user's approval.

### KI-088: The base image has unfixed `perl` vulnerabilities

- **Status:** Accepted (2026-12-23)
- **Detail:** Docker Scout reports 2 critical and 1 high vulnerability (CVE-2026-151128,
  CVE-2026-151129, CVE-2026-148636) in Debian 13's `perl`, inherited from `python:3.12-slim`,
  with no fixed version yet. Perl is part of Debian's essential packages; Knowrix never runs it
  and passes no user input to a shell. No other package in the image has a critical or high
  vulnerability.
- **Fix:** rebuild the image when Debian publishes fixed packages (`docker scout cves
  knowrix-backend:latest --only-severity critical,high`).

### KI-089: One API container and one database: no failover

- **Status:** Accepted (sized for one server)
- **Detail:** a deployment replaces the API container, so the API is unavailable for a few
  seconds; a failed server takes everything down until it is restored from backup.
- **Fix when needed:** several API containers behind the proxy (the API keeps no state in its
  process: sessions are tokens, counters are in Redis), a managed PostgreSQL with failover.

### KI-090: Rate limits behind a proxy depend on the proxy's header

- **Status:** Accepted (documented in DEPLOYMENT.md)
- **Detail:** since Frontend Phase 6 the web server takes `X-Forwarded-For` from private
  networks only and the API trusts only the web server. A proxy that does not send it makes all
  clients share one limit; binding the port to anything but 127.0.0.1 would let clients forge the
  header.
- **Fix:** keep the proxy configuration from DEPLOYMENT.md and the port on 127.0.0.1.
- **Update (2026-12-30):** behind Vercel all visitors arrive from Vercel's addresses; password
  guessing is now limited per account as well (KI-105).

### KI-091: Evaluation runs have no time limit

- **Status:** Accepted
- **Detail:** the job time limit covers document jobs; evaluation runs are bounded by their
  number of questions, a cost limit and each answer's deadline instead, and only administrators
  start them.

### KI-092: Smart App Control blocks some frontend tools' native modules

- **Status:** Mitigated (2026-12-23, Frontend Phase 1)
- **Detail:** the Vite template's linter (oxlint) loads an unsigned native module, which Smart
  App Control blocks ("An Application Control policy has blocked this file"). Vite 8, Tailwind 4
  and the other tools in use load without problems.
- **Mitigation:** ESLint (plain JavaScript) instead of oxlint. If another tool is blocked,
  prefer a JavaScript or WebAssembly alternative, or run it in Docker; never weaken Smart App
  Control.

### KI-093: The first visit shows a 401 in the browser console

- **Status:** Accepted
- **Detail:** on opening the app, it asks `/auth/refresh` whether a cookie session exists; with
  none, the API answers 401 and browsers log it in the console. It is expected and harmless.

### KI-094: Markdown code blocks lose their line breaks

- **Status:** Open (backend ingestion; seen in Frontend Phase 2)
- **Detail:** the Markdown reader joins the lines of a fenced code block into one paragraph, so a
  diagram or a command list in a Markdown document reads as one long line in the document's text
  and its search pieces. Prose is unaffected. Related: KI-031.
- **Fix:** keep fenced code blocks as their own block kind with their line breaks (a backend
  change with a migration of the block kinds, and re-processing of Markdown documents).

### KI-095: The Ask page has only been seen with the stand-in model

- **Status:** Open (waiting for the user's API key, like KI-057)
- **Detail:** the stand-in model answers with the first sentence of the best passage, so the Ask
  page's handling of long answers, several citations per sentence, partly supported answers and
  conflicts is checked by tests with recorded answers, not yet with real Claude answers.
- **Fix:** look at real answers on the Ask page once the key is set.

### KI-096: A stopped answer may still be saved

- **Status:** Accepted
- **Detail:** "Stop answering" closes the connection; the server may already have finished and
  saved the answer, which then appears when the conversation is opened again. Since KI-103 a
  stopped answer is always saved, as far as it got, so that its cost counts.

### KI-097: Browser tests need Docker locally

- **Status:** Accepted
- **Detail:** Playwright's own Chromium is an unsigned program that Smart App Control may block,
  so the browser tests run locally in Microsoft's Playwright image (about 2 GB) sharing the web
  container's network; in CI they run directly on Linux.

### KI-098: A development .env in the terminal broke the production start

- **Status:** Resolved (2026-12-23)
- **Detail:** VS Code's terminal (`python.terminal.useEnvFile`) loads the development `.env`, and
  Docker Compose prefers a terminal's variables over `--env-file`, so the development
  `POSTGRES_PASSWORD` replaced the production one: `migrate` failed with "password authentication
  failed for user knowrix" and nothing else started. Found by the user on the first try.
- **Fix:** every production setting has a `PROD_` name no development file uses;
  `deploy/make_env.py` converts an existing `.env.production` and keeps its values. Checked by
  starting the stack with both development files loaded into the environment.

### KI-099: Word files with hand-typed headings were one undivided section

- **Status:** Resolved (2026-12-23); one part open (below)
- **Detail:** found with the owner's résumé: its section titles were bold or capital lines in
  the "Normal" style, not Word headings, so Knowrix saw no sections and made 2 pieces that mixed
  several topics. Short questions scored below the abstention cut-off ("achievements" −4.93,
  "What are my achievements?" −6.87) and were answered "not found". A heading at the very end
  (a bare "ACHIEVEMENTS" with nothing after it) also became a piece of its own, which won
  searches for that word with nothing to quote.
- **Fix:** the Word reader treats a short line that is all bold or ALL CAPITALS, not a sentence
  and not a list item, as a heading (the résumé: 0 → 9 sections, 2 → 5 pieces); a trailing
  heading joins the section before. "achievements" now scores −3.18, "projects" −1.25, "What
  are my technical skills?" +3.76.
- **PDFs too (same day):** the PDF reader found headings only by a bigger font; it now also
  takes short all-bold (by font name) or all-capital lines in the body size as headings. The
  owner's résumé as a PDF: 2 → 5 pieces; "What are his technical skills?" +0.63, "education"
  −1.28, even the misspelt "what are his techinical skills" −3.16 now pass.
- **Still open:** some natural résumé questions remain below the cut-off ("What is my
  education?" −6.76, "What projects have I worked on?" −5.98). The cut-off was calibrated on
  prose documentation (KI-062); recalibrating it needs résumé-like questions, ideally with the
  real model (KI-057).

### KI-107: Parallel questions could pass the spending limit

- **Status:** Resolved (2026-12-30)
- **Detail:** the daily spending limit is checked before an answer starts and its cost is
  known only at the end, so twenty questions sent at the same moment all passed the check.
- **Fix:** a user may have at most `KNOWRIX_CHAT_MAX_CONCURRENT_PER_USER` answers (default 2)
  being written at once, counted in Redis (shared by every process) or memory. A slot is taken
  before the spending check and given back however the answer ends; one left by a crashed
  process expires after 10 minutes. More gives 429 `answers_in_progress`. The limit can still
  be passed by at most that many answers, and the server-wide limit by that many per user.

### KI-108: A stolen password could not be changed, nor sessions ended

- **Status:** Resolved (2026-12-30)
- **Detail:** there was no way to change a password or end other sessions; a stolen session
  lasted up to seven days.
- **Fix:** `POST /auth/password` (the app's Account page) sets a new password, and
  `POST /auth/logout-everywhere` ends every session. Both revoke every refresh token and record
  `users.sessions_valid_after`; access tokens issued before it are refused, so other devices
  are signed out at once, not after 15 minutes. A wrong current password counts towards the
  account's login pause (KI-105). Audited as `auth.password_changed`,
  `auth.password_change_failed` and `auth.logged_out_everywhere`.
- **Still open:** no "forgot password" by email (there is no email sending); the owner can
  turn an account off with `python -m app.admin disable`.

### KI-109: Administrators' answers read every user's documents

- **Status:** Resolved (2026-12-30)
- **Detail:** answers for administrators searched every user's documents (TD-045). A user could
  upload a document with instructions aimed at the model, and they would reach the model when
  the owner asked a question. The prompt tells the model to ignore such instructions, but that
  was never measured with the real model (KI-057).
- **Fix:** answers read only the asker's own documents, administrators' too. Listing and search
  for administrators still see every document (no model reads them there).

### KI-103: Stopping an answer just before the end made it free

- **Status:** Resolved (2026-12-30)
- **Detail:** a streamed answer was saved, with its cost, only after the model finished. A
  reader who closed the tab or pressed Stop just before the end was billed by Anthropic but
  recorded nothing, so the daily spending limit never counted it. An answer from a model with
  no price (a refusal fallback) was also recorded as costing nothing.
- **Fix:** an answer the reader leaves, or that breaks after the model started writing, is
  saved as `unverified` with stop reason `unfinished` and a cost estimated from its length
  (about four characters a token, prompt included). A model failing before it writes anything
  (a connection error) was not paid for and saves nothing. A model without a price is priced
  as the configured model.

### KI-104: One invite code made any number of accounts, each with its own limits

- **Status:** Resolved (2026-12-30)
- **Detail:** the invite code is one shared phrase. Anyone holding it could create accounts
  without end (10 a minute per address), each with a fresh daily spending limit and 1 GiB of
  storage, so the per-account limits did not bound the bill or the disk. An account could not
  be turned off without editing the database.
- **Fix:** limits for the whole server: `KNOWRIX_REGISTRATION_MAX_USERS`,
  `KNOWRIX_CHAT_TOTAL_DAILY_SPEND_LIMIT_USD` and `KNOWRIX_STORAGE_TOTAL_QUOTA_BYTES` (production
  defaults 50 accounts, $2 a day, 5 GiB). `python -m app.admin disable <email>` turns an
  account off at once and ends its sessions; `enable` turns it back on. Both are audited.
- **Still open:** the code itself is shared and reusable; per-person invite codes would let
  the owner see and withdraw who joined.

### KI-105: Behind Vercel, sign-in limits counted Vercel's addresses

- **Status:** Resolved (2026-12-30)
- **Detail:** on the Vercel address the tunnel sees Vercel's servers, not visitors (KI-090),
  so visitors share the per-address sign-in limit: ten wrong passwords a minute from anyone
  could block sign-in for everyone behind the same address, and guesses spread over many
  addresses got more tries than intended. The visitor's own address cannot be trusted there:
  the tunnel can be reached without Vercel, so any header could be forged.
- **Fix:** wrong passwords are counted per account, from any address (`login_failures`, 10 an
  hour); once reached, every login to that account waits for the hour to end, the right
  password included. The per-address limit is a flood ceiling of 30 a minute. Counters are
  named by a hash of the email, so Redis holds no addresses.
- **Trade-off:** someone who knows an email can pause that account's logins for up to an hour
  (existing sessions keep working). Registration reveals whether an email exists (KI-020).

### KI-106: Many accounts could fill the server's disk

- **Status:** Resolved (2026-12-30)
- **Detail:** each account may store 1 GiB and upload 30 files a minute; with KI-104 the disk
  of the PC that hosts Knowrix could be filled.
- **Fix:** `KNOWRIX_STORAGE_TOTAL_QUOTA_BYTES` refuses uploads (422 `quota_exceeded`) once
  everyone's files together would pass it.

### KI-102: The free demo forgets uploaded files when it restarts

- **Status:** Accepted (2026-12-28)
- **Detail:** Hugging Face's free Spaces have no persistent disk. Uploaded originals live in
  /tmp and are lost on restart; their text and pieces stay in the Neon database, so answers and
  search keep working, but processing a document again or downloading its original fails.
  Sessions also end on restart unless `JWT_SECRET` is set.
- **Next:** paid persistent storage, or object storage for uploads.

### KI-101: A named section ranked second was still refused

- **Status:** Resolved (2026-12-28)
- **Detail:** on the owner's résumé with the real model, "about his projects" was refused: the
  reranker put the SUMMARY (which mentions projects) first at −6.97 and the PROJECTS piece
  second at −7.47, and KI-100's rule only read the best passage's section.
- **Fix:** the question may name the section of any of the three best passages. Measured by the
  CI evaluation gate on the benchmark (see the pull request).

### KI-100: Natural résumé questions were refused before the model

- **Status:** Resolved (2026-12-23)
- **Detail:** after KI-099, "What is his education?" (−6.76) and "What projects has he built?"
  (−5.96) still fell below the abstention cut-off (−4.0), calibrated on prose documentation
  (KI-062): the reranker scores such questions low against short, list-like sections. And
  request words ("details") counted as topic words absent from the documents, so "what about
  his education details" was refused as naming unknown terms.
- **Fix:** a question that names the section its best passage comes from ("education" and
  EDUCATION) is weak evidence, not insufficient: the model is asked and the answer is marked
  weakly supported. Chunks record every section they touch. Request words (tell, explain,
  describe, give, show, list, detail(s), information, info) are not topic words. On the
  benchmark, abstention accuracy 0.910 → 0.920 (one answerable question no longer refused; no
  unanswerable one let through); retrieval unchanged. On the owner's résumé, all four education
  and projects questions are answered; salary and favourite food stay "not found".

## Bugs

None open.

Fixed in Phase 8, found by Claude's end-to-end evaluation (23 uploads in quick succession on
the live server): **a burst of uploads exhausted the connection pool.** FastAPI closed each
request's database session only after the request's background tasks had finished, so every
upload kept one pooled connection for its whole processing run, while the run needed a second
one for itself. After 15 uploads (pool of 5 plus 10 overflow) every run and the next upload
waited for a connection, and after the 30 s pool timeout uploads answered 503 ("database
temporarily unavailable") and the runs failed. The tests could not show it: the test client
runs background tasks one at a time before returning. Fixed by closing the session as soon as
the endpoint's response is built (`scope="function"`, TD-078); covered by
`test_a_request_returns_its_connection_before_background_work_starts`, which checks that no
connection is checked out when background work starts. The rerun processed all 23 documents
with no error. The failed runs' throwaway accounts and their 30 failed documents and stored
files were removed from the development database.

Fixed in Phase 6, all found by Claude's draft tests before any code was written by the user:
the sentence splitter searched back to the start of the text for every full stop, so a long
text took more than 120 s (now a fixed 40-character look-back; TD-064); the `tables_split`
metric compared every table with every chunk (now a sorted search); and
`test_deleting_a_user_deletes_their_documents` counted every document in the test database, so
it failed when the new chunk tests had left documents behind (now it counts only its own
user's documents).

Fixed in Phase 5, found by Claude's draft tests and review before any code was committed:
an HTML `<title>` outside `<head>` appeared as a paragraph (now removed and used only as the
title; `test_html_title_outside_a_head_is_not_content`), and two equal neighbouring cells in a
Word table were merged into one (now only a truly merged cell is read once;
`test_word_headings_paragraphs_and_tables_in_order`).

Fixed in Phase 4: endpoints read the settings from `.env` (the cached `get_settings()`) instead
of the settings the app was created with, so a test app with a 50 KB upload limit still
accepted a bigger file. Found by the Phase 4 draft tests before any code was committed; fixed
with `get_app_settings` (TD-048) and covered by
`test_bad_uploads_are_refused_and_nothing_is_stored`.

Fixed in Phase 2: deleting a role still in use produced a NOT NULL error instead of a clean
409, because the ORM tried to clear the users' `role_id` itself. Fixed with
`passive_deletes="all"` (TD-028) and covered by `test_role_in_use_cannot_be_deleted`.

## Technical debt

### KI-007: 500 responses have no `X-Request-ID` header

- **Status:** Resolved (2026-12-23, Phase 18): the 500 handler adds the request ID, the trace ID
  and the security headers (`test_responses_carry_security_headers_and_500s_their_ids`)
- **Detail:** Unhandled exceptions are turned into a 500 response by Starlette's outermost
  `ServerErrorMiddleware`, which runs outside `RequestContextMiddleware`, so the header is not
  added. The `request_id` in the JSON body is still correct, and the access log records the 500.
  Verified 2026-12-05.
- **Fix later:** Catch unhandled exceptions inside the request middleware, or add the header in
  the 500 handler. Revisit in Phase 17 (observability).

### KI-008: `httpx2` logs every outgoing request at INFO

- **Status:** Open
- **Detail:** The `httpx2` logger writes `HTTP Request: GET <full URL> ...` at INFO. Today this
  only appears in tests. Once the backend calls external services (LLM API in Phase 12), full
  URLs could include query parameters with sensitive data.
- **Fix:** Set the `httpx2` and `httpcore2` loggers to WARNING in `configure_logging` before
  the first outgoing HTTP call (Phase 12 at the latest).

### KI-009: `KNOWRIX_DEBUG` is defined but unused

- **Status:** Open (by design for now)
- **Detail:** `Settings.debug` exists, but it is deliberately not passed to `FastAPI(debug=...)`,
  because that would return full tracebacks to clients.
- **Action:** Use it only for safe developer conveniences, or remove it in Phase 20.
