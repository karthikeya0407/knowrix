# Backend Phase 5 Completion Report: Document Ingestion Pipeline

- **Date:** 2026-12-08 (started and finished the same day, after the Phase 4 approval)
- **Status:** Complete; awaiting the gate approval
- **Commits:** `478cda7` (ingestion: 31 files), plus this documentation commit

## Objective

Turn every uploaded file into clean text **with provenance** (which version, page and
section each piece came from), reliably, for PDF, DOCX, HTML, Markdown and TXT. Handle
damaged, password-protected, scanned, empty and oversized files, tables, and repeated
headers and footers. No chunking, embeddings or search (those start in Phase 6).

## Delivered

| Deliverable | Evidence |
|---|---|
| Parsers | `app/ingestion/`: `pdf.py` (pdfplumber), `word.py` (python-docx), `webpage.py` (Beautiful Soup, `html.parser`), `plain_text.py` (TXT, Markdown), one interface (`ParsedDocument`) (TD-049, TD-052, TD-053) |
| Cleaning | `cleaning.py`: NFKC, invisible and control characters removed, hyphenated line ends joined only before lowercase letters, spaces and blank lines normalised (TD-051) |
| Headers, footers, page numbers | Removed from PDFs by position and repetition, numbers ignored when comparing; the count is kept in the metadata (TD-052) |
| Tables | Kept as `table` blocks (`cell \| cell`, one row per line) in PDF, DOCX, HTML and Markdown; merged Word cells read once |
| Provenance | `document_blocks`: kind, text, page (PDF), section (nearest heading), `start_char` / `end_char` in the version's whole text (TD-050) |
| Metadata | `extracted_metadata` on each version: title, author, creation date, block / character / word counts, pages without text, `needs_ocr`, `duplicate_of`; `page_count` for PDFs |
| Scanned PDFs | Detected and reported, not read: partly scanned → `ready` with `needs_ocr`; fully scanned → `failed` (`needs_ocr`) (TD-054, the user's decision) |
| Duplicates | `text_hash` (SHA-256 of the cleaned text); the same text in another of the owner's documents is recorded as `duplicate_of` (TD-058) |
| Failures | Damaged, password-protected, empty, too many pages, ZIP bomb, missing file: the job and document fail with a short reason the owner can act on (TD-057) |
| Background processing | Job queued with every upload and version; `IngestionRunner` runs after the response, parses in a worker thread, locks document then job, newest version decides the status (TD-055) |
| Restart recovery | Jobs interrupted by a restart are marked failed at startup (TD-056) |
| Endpoints | `POST /api/v1/documents/{id}/process` (202, 409 while processing), `GET /api/v1/documents/{id}/content` (paged blocks, 409 unless `ready`); `processing_error` in status; `page_count` on versions (TD-059, [API_DOCUMENTATION.md](../API_DOCUMENTATION.md#document-endpoints)) |
| Audit log | `document.processed`, `document.processing_failed`, `document.processing_requested`: counts and reason codes only |
| Database | Migration `5ae1e4bc35c6`: `document_blocks`; `text_hash` (indexed) and `extracted_metadata` on `document_versions` |
| Configuration | `KNOWRIX_INGESTION_MAX_PAGES` (default 2000); `.env.example` |
| Storage | `FileStorage.load` (read a stored file back, in a worker thread) |
| Repositories | `DocumentBlockRepository`, `ProcessingJobRepository`; `DocumentVersionRepository.latest`, `find_document_with_text` |
| Tests | 66 new: 48 without the database (cleaning, parsers), 18 end-to-end; 3 Phase 4 tests updated (166 in total) |

## New dependencies

| Package | Version | Why | Smart App Control |
|---|---|---|---|
| pdfplumber | 0.11.11 (with pdfminer.six 20260107, pypdfium2 5.15.2, Pillow 13.0.0, cryptography 51.0.1) | PDF text with positions and font sizes, and tables (TD-049) | Compiled parts imported **and** run on test files in a throwaway environment first |
| python-docx | 1.2.0 (with lxml 6.2.1) | DOCX paragraphs, headings, tables, properties | Same |
| beautifulsoup4 | 4.15.0 (with soupsieve 4.1.4) | Lenient HTML parsing | Pure Python; tested the same way |

All are MIT, BSD or Apache 2.0 licensed.

## Verification (2026-12-08)

| Check | Result |
|---|---|
| `uv run python -m pytest` (user's run) | ✅ 166 passed in 22.24 s |
| `uv run python -m pytest -m "not integration"` | ✅ 107 passed, 59 deselected in 1.38 s |
| `uv run ruff check .` / `ruff format .` | ✅ All checks passed / 1 file reformatted (a pasted trailing line of spaces), 71 unchanged |
| `uv run python -m alembic check` / `current` | ✅ no new upgrade operations / `5ae1e4bc35c6 (head)` |
| Every user-written file compared with the tested draft | ✅ all 72 Python files identical |
| Server start with the new startup step | ✅ "Application startup complete.", no warning |
| Live check on port 8001 (Claude, HTTP requests from a script, throwaway account) | ✅ Markdown and PDF → `ready` with correct blocks, sections, pages and positions; 4 problem files → `failed` with their reasons; content 409 for failed documents; process again 202 → `ready`; someone else's document 404; no login 401; database rows and audit details checked; check documents deleted |
| Staged diff scanned before the commit | ✅ no `.env`, `uploads` or `.vscode`; neither real secret; no tokens; no private email |
| Commit uses the GitHub noreply email; `main` pushed | ✅ `0e13920..478cda7` |

Full results: [TESTING_REPORT.md](../TESTING_REPORT.md).

## Security review

Details in [SECURITY.md](../SECURITY.md).

- Uploaded files are treated as hostile input: every parser error becomes a fixed message;
  a damaged file can only fail its own job. ZIP bombs (KI-024, now resolved), oversized PDFs
  and empty files are refused with tests.
- The new endpoints keep the Phase 4 rule: someone else's document answers 404.
- Duplicate detection never looks at other users' documents.
- No document text in logs or audit events (tested); logs keep only error types.
- HTML is only parsed, never rendered, executed or used to fetch anything.
- **Not yet protected:** no time limit per job (KI-032); parsing shares the API process
  (KI-025 to KI-027); still no rate limiting (KI-015) or storage quota (KI-022). The API must
  still run only on a developer machine, as one server process (KI-026).

## Performance review

No load benchmarks were run. Measured once: a dense, synthetic 100-page PDF takes a median
7.16 s to read (about 70 ms per page; 510 blocks, 170,688 characters). Parsing therefore runs
after the upload's response and in a worker thread; under load it would still slow other
requests, which is why it moves to separate workers in Phase 15. Details:
[PERFORMANCE_REPORT.md](../PERFORMANCE_REPORT.md).

## Documentation

- **Updated:** TECHNICAL_DECISIONS (TD-049 to TD-059), KNOWN_ISSUES (KI-024 resolved; KI-025
  to KI-032 new; KI-001 disk re-checked: 23.1 GB on C:), API_DOCUMENTATION (process, content,
  status reasons, ingestion overview), DATABASE_SCHEMA (`document_blocks`, new version
  columns, audit actions, migration), SECURITY, TESTING_REPORT, PERFORMANCE_REPORT,
  BACKEND_ARCHITECTURE (version 5.0, ingestion flow), BACKEND_ROADMAP (Phase 6 preview),
  CHANGELOG, PROJECT_STATUS, README.
- **New:** this report.

## Problems met and how they were solved

| Problem | Root cause | Fix |
|---|---|---|
| A Phase 4 test failed in the draft (`failed` instead of `uploaded`) | Its "PDF" was only a header line; it was now really processed | Real PDFs from a new `tests/pdf_factory.py`; the test now expects `ready` |
| An HTML `<title>` outside `<head>` became a paragraph | Only `<head>` was removed; browsers accept a title in the body | `title` removed with the other non-content tags, after reading it as metadata (new test) |
| Two equal neighbouring Word cells were merged into one | Merged cells were detected by comparing text | python-docx returns the same cell object for a merged cell: compared by identity (test changed) |
| Three Ruff findings in the draft | A constant named `PASSWORD`, a closure inside a loop, `%` formatting | Renamed `LOCKED`, loop restructured, f-strings |
| `updated_at` could not be read after a commit in async code | The database sets it on update, so the value expires | The status is read again with fresh values after committing |
| The commit command failed once (`pathspec … did not match`) | My `git commit -F -` expected a pipe; PowerShell passed the message as an argument | `git commit -m @'…'@`; nothing had been committed |
| `/docs` uploads returned 401 | The token was not entered with **Authorize** (and an older test account's password was forgotten) | New made-up test account; the rest of the live check was done by Claude with a script |

## Incomplete or deferred work

| Item | Status |
|---|---|
| OCR for scanned pages | Later, in the Linux containers (KI-029, TD-054) |
| Processing in separate workers with retries and time limits | Phase 15 (KI-025, KI-026, KI-027, KI-032) |
| Better PDF layout handling (columns, tables without lines) | Measure with real documents in Phase 14 (KI-030) |
| Markdown emphasis and list markers in the text | Decide with chunking, Phase 6 (KI-031) |
| The Phase 4 test document in the development database (no job) | Process it with `POST /process` as its owner, or ignore it (KI-028) |
| Tests for simultaneous `/process` requests, the runner's crash path, recovery with the database down | Reviewed in code; tests later (TESTING_REPORT gaps) |
| Free space on C: (23.1 GB) | Before Phase 7 (KI-001) |
| Delete old `C:\dev\rag-platform` folder | Open (KI-006) |

## Lessons learned

- Old tests can hide behind fake data: a "PDF" that was only a header line passed every
  Phase 4 test, but the first real parser failed it. Test files should be real files.
- Building test documents in code (`pdf_factory`, python-docx) makes every expected block
  exact and keeps binary files out of the repository.
- Compare things by identity when the library gives you identity: equal text is not the
  same cell.
- Background work needs a plan for the moment the server stops; marking interrupted jobs at
  startup is simple and testable, but only correct with one server process.
- Keep parsing free of HTTP and database code, so moving it to a worker later is a move, not a
  rewrite.

## Gate

Phase 6 (Intelligent Chunking Engine) starts only after the approval:
**"PHASE COMPLETED — START NEXT PHASE"**.
