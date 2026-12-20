# Backend Phase 6 Completion Report: Intelligent Chunking Engine

- **Date:** started 2026-12-08 (after the Phase 5 approval), finished 2026-12-20. Worked on
  2026-12-08, 2026-12-09 and 2026-12-18 to 2026-12-20.
- **Status:** Complete; awaiting the gate approval
- **Commits:** `655810c` (chunking: 22 files, including the Phase 5 approval and Phase 6
  plan doc edits), documentation commit to follow

## Objective

A reusable, configurable and **measured** chunking engine (master instruction): fixed-size,
recursive, sentence-based, semantic, overlapping and metadata-aware chunking. Every chunk
keeps its document, version, sequence, page(s), exact source location and relevant metadata,
so later answers can cite their source. No embeddings or search (those start in Phase 7).

## Delivered

| Deliverable | Evidence |
|---|---|
| Chunking package | `app/chunking/` (734 lines): no database or web code, blocks in, chunks out; one `ChunkingConfig` for every strategy (TD-060) |
| Strategies | `fixed` (exact token windows), `recursive` (paragraph → sentences → lines → words), `sentence`, `semantic`, all built on one packing step with overlap of whole units (TD-061) |
| Metadata-aware chunking | One group per section (heading-only sections join the next); tables that fit are never split; each chunk records `section`, `pages`, `block_kinds` (TD-062) |
| Provenance | Every chunk is exactly `whole_text[start_char:end_char]` of its version; `page_number` = first page; tested for every strategy (TD-060) |
| Token counting | `TokenCounter` interface; `ApproximateTokenCounter` (`approximate-v1`) until the model's tokenizer in Phase 7 (TD-063, the user's decision) |
| Sentence splitting | Rule-based, linear time, character positions only (TD-064) |
| Semantic chunking | Against an `Embedder` interface; topic changes scored over a window of 2 sentences, up to 20% of borders; stand-in `HashingEmbedder` until Phase 7 (TD-065, the user's decision) |
| Metrics | `measure`: sizes (min, mean, median, p95, max), over limit, small share, sentence ends, tables split, mixed sections, overlap, coverage |
| Defaults and settings | Recursive, 512 tokens, 64 overlap, metadata-aware (the user's decision, provisional until Phase 8); `KNOWRIX_CHUNKING_STRATEGY`, `KNOWRIX_CHUNK_SIZE_TOKENS`, `KNOWRIX_CHUNK_OVERLAP_TOKENS`, `KNOWRIX_CHUNKING_METADATA_AWARE` in `.env.example`; checked at startup (TD-066) |
| Pipeline | Chunking runs in the ingestion job's worker thread right after reading; chunks saved in the commit that makes the document `ready`; cleared when processing fails; `chunk_count` and `chunking` in the version's metadata; `chunks` count in the audit event (TD-067) |
| Endpoints | `GET /api/v1/documents/{id}/chunks` (paged, 409 unless `ready`) and `POST /api/v1/documents/{id}/chunks/preview` (other settings, metrics, nothing saved) (TD-068, [API_DOCUMENTATION.md](../API_DOCUMENTATION.md#document-endpoints)) |
| Repositories | `ChunkRepository` (`replace`, `list_for_version`, `count_for_version`); `DocumentBlockRepository.all_for_version` |
| Experiment | `experiments/chunking_comparison.py`; Experiment D part 1 recorded as EXP-D-1 ([EXPERIMENT_LOG.md](../EXPERIMENT_LOG.md)) |
| Database | **No migration**: the Phase 2 `chunks` table already had every column; `alembic check` clean |
| Tests | 55 new: 44 unit tests without the database, 11 end-to-end; 2 earlier tests updated (221 in total) |

## New dependencies

**None.** Token counting, sentence splitting and the stand-in embedder are written in the
project (TD-063 to TD-065). `uv.lock` is unchanged.

## Verification (2026-12-20)

| Check | Result |
|---|---|
| `uv run python -m pytest` (user's run) | ✅ 221 passed in 21.39 s |
| `uv run python -m pytest -m "not integration"` | ✅ 151 passed, 70 deselected in 1.26 s |
| `uv run python -m pytest tests/test_chunking.py` (user's run, 2026-12-09) | ✅ 44 passed in 0.19 s |
| `uv run ruff format .` / `ruff check .` (user's run) | ✅ 82 files left unchanged / All checks passed |
| `uv run python -m alembic check` / `current` | ✅ no new upgrade operations / `5ae1e4bc35c6 (head)` |
| Every user-written file compared with the tested draft | ✅ all 36 files identical (after the fixes listed under "Problems met") |
| Experiment D part 1 (user's run) | ✅ 24 rows; over limit 0 and coverage 100% in every row; the same patterns as the recorded run |
| Live check on port 8001 (Claude, HTTP requests from a script, throwaway account) | ✅ upload → `ready`; 2 stored chunks (one per section, table whole, exact positions, default `chunking` description); fixed 32-token preview with metrics; stored chunks unchanged after the preview; 422 for overlap = size; 404 for another user; 401 without login; delete 204, then 404 |
| Staged diff scanned before the commit | ✅ 22 files; no `.env`, `uploads` or `.vscode`; no real secret value; no tokens; no private email |
| Commit uses the GitHub noreply email; `main` pushed | ✅ `91fafcd..655810c` |

Full results: [TESTING_REPORT.md](../TESTING_REPORT.md).

## Experiment D, part 1 (summary)

On the project's 21 documentation files (73,631 tokens), 24 configurations (EXP-D-1):

- No chunk was over the size and no text was lost, in any configuration.
- Metadata-aware chunking split **0** tables and mixed **0** sections; without it, 10–43
  tables were split and 84–228 chunks mixed sections.
- Fixed-size chunks without metadata-awareness ended at a sentence only 10–32% of the time;
  recursive, sentence and semantic 96–99.7%.
- The cost of metadata-awareness: 28% small chunks at 512 tokens, 68% at 1024, because many
  sections are short.
- Real overlap was far below the configured 12.5% for sentence-based strategies (KI-033).
- Semantic was about 2.5× slower (with a stand-in embedder).

The recommended default (recursive, 512, 64, metadata-aware) keeps every rule. **Search
quality was not measured**: that is part 2, with retrieval metrics in Phase 8.

## Security review

Details in [SECURITY.md](../SECURITY.md).

- The new endpoints keep the ownership rule: someone else's document answers 404; no login
  answers 401 (tested and checked live).
- Preview settings are validated before any work (422), and the preview never saves.
- Chunks follow the document's life: replaced on reprocessing, removed on failure and on
  delete (tested).
- Audit events and logs hold counts and error types only, never chunk text (tested).
- No new dependencies, so no new third-party code.
- On the machine: Python 3.12 had been uninstalled (2026-12-14); it was reinstalled from the
  signed python.org installer, and Smart App Control stayed on when it blocked psycopg's DLL
  once more (KI-002, KI-013).
- **Not yet protected:** no rate limiting, including the CPU-using preview (KI-015, KI-036);
  parsing and chunking share the API process (KI-025 to KI-027). The API must still run only
  on a developer machine, as one server process.

## Performance review

No load benchmarks were run. Measured: chunking costs about 1.5–4 ms per 1,000 tokens
(semantic 3.5–6.5 ms); the whole documentation corpus as one 250 KB document chunks in a
median 116 ms (recursive), against about 70 ms **per page** to read a PDF (Phase 5). So
chunking runs inside the existing ingestion job, and the preview can run during a request.
Details: [PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md).

## Documentation

- **Updated:** TECHNICAL_DECISIONS (TD-060 to TD-068), KNOWN_ISSUES (KI-033 to KI-039 new;
  KI-001 disk: 21 GB on C:; KI-002 Python reinstalled; KI-004 phase corrected to 9; KI-013
  seen a second time; KI-031 decided for Phase 6), EXPERIMENT_LOG (EXP-D-1),
  API_DOCUMENTATION (chunks, preview, metrics), DATABASE_SCHEMA (chunks columns as used,
  metadata keys, audit `chunks`, no migration), SECURITY, TESTING_REPORT,
  PERFORMANCE_REPORT, BACKEND_ARCHITECTURE (version 6.0, chunking flow, settings),
  BACKEND_ROADMAP (Phase 6 delivered, Phase 7 preview), CHANGELOG, PROJECT_STATUS, README.
- **New:** this report.

## Problems met and how they were solved

| Problem | Root cause | Fix |
|---|---|---|
| First unit tests expected wrong token counts | Words such as "Kittens" or "Postgres" are longer than 6 letters, so they count as 2 tokens | Test sentences rewritten with words of at most 6 letters (exactly 5 tokens per sentence) |
| The semantic test missed the real topic change | Breaks were taken in text order, and the minimum-distance rule then blocked the real one | Breaks chosen least-similar first, then spaced |
| A test hung for more than 120 s | The sentence splitter searched back to the start of the text for every full stop (quadratic) | Fixed 40-character look-back (TD-064) |
| The `tables_split` metric was also quadratic | Every table was compared with every chunk | Sorted search (`bisect`) |
| A preview test got 422 | The default overlap (64) was not smaller than the test's size (32); then each test section fitted in one 64-token chunk | The test sets overlap 0 and the chunk tests use 40 tokens |
| `test_database.py` failed only in the full run | It counted every document in the test database; the new chunk tests leave documents behind | It counts only its own user's documents |
| A helper function was returned instead of called (`_relative`) in the draft | Typo in the draft | Called with the text; covered by the strategy tests |
| The first `.env.example` "saved" was not on disk | The editor had not saved the file | Checked on disk (the real `.env` only by presence); saved again and verified |
| Unit tests run from the wrong folder ("file or directory not found") | pytest ran in `C:\dev\knowrix` instead of `backend` | `cd C:\dev\knowrix\backend` first |
| A hand edit of `test_database.py` broke the file twice | Pasting over a triple-clicked line removed the line break, then the fix removed a bracket | The tested file copied into place with `Copy-Item`, then verified |
| The new end-to-end tests ended up in `tests/test_chunking.py`, replacing the 44 unit tests | The two file names are very close; the paste went into the open file | Found by the final whole-project comparison; both files restored from the tested copies |
| No `uv run` command worked on 2026-12-20 ("No Python at …Python312…") | Python 3.12 was uninstalled on 2026-12-14 (cause unknown) | Same signed python.org 3.12.10 reinstalled with winget into the same folder; the virtual environment worked again unchanged (KI-002) |
| Smart App Control blocked psycopg's OpenSSL DLL once | Probably a failed cloud reputation lookup (KI-013) | Ran again; loaded normally from then on; Smart App Control left on |
| The pre-commit secret scan reported "0 files" | The script read only unstaged changes, and everything was already staged | Script extended to the staged diff; rerun: 22 files, clean |
| The manual check script could not import `httpx` | `httpx` is not installed in the project (the dev client is `httpx2`, TD-022) | A small standard-library (`urllib`) client in the scratch folder |

## Incomplete or deferred work

| Item | Status |
|---|---|
| Search quality per strategy (Experiment D part 2) | Phase 8, with Recall@K, MRR, NDCG@K on a question set |
| The model's own tokenizer instead of `approximate-v1` | Phase 7 (KI-034); documents processed again then |
| Semantic chunking with a real embedding model | Phase 7 (KI-035), then Experiment D again |
| Overlap smaller than configured (whole sentences only) | Decide with Phase 8 measurements (KI-033) |
| Many small chunks from short sections | Compare merging or section-path prefixes in Phase 8 (KI-038) |
| Experiment corpus is Markdown only | Add PDFs, Word and HTML to the evaluation set (Phase 14) |
| Rate limiting, including the preview | Phase 16 (KI-015, KI-036) |
| Documents processed before Phase 6 have no chunks | Process again; all documents are reprocessed in Phase 7 anyway (KI-037) |
| `--reload` watches `.venv` | Use `--reload-dir app` if it recurs (KI-039) |
| Free space on C: (21 GB) | **Before Phase 7** (KI-001) |
| Delete old `C:\dev\rag-platform` folder | Open (KI-006) |

## Lessons learned

- Test data should make the expected answer easy to work out by hand: sentences of exactly
  5 tokens turned every chunk border into simple arithmetic and exposed wrong expectations
  at once.
- Performance bugs hide in "obvious" code: a look-back to the start of the text was correct
  but quadratic. A long test input found it before any user saw it.
- A test that counts "everything in the table" breaks as soon as other tests add data;
  count only what the test itself created.
- Measuring the shape of chunks is cheap and catches broken rules, but it cannot pick the
  best strategy: that needs search-quality numbers, so the defaults stay provisional.
- Exact provenance (every chunk a slice of the stored text) is a strong rule: it decided
  where Markdown clean-up must happen (when reading, not when chunking).
- When hand edits keep going wrong, copying the tested file is safer than a third edit; a
  final whole-project comparison catches what single-file checks miss.

## Gate

Phase 7 (Embedding Engine and Vector Storage) starts only after the approval:
**"PHASE COMPLETED — START NEXT PHASE"**.
