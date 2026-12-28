# Frontend Phase 2 Report: Documents

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Plan:** [FRONTEND_ROADMAP.md](../FRONTEND_ROADMAP.md)

## Goal

Everything a person does with their documents: upload them and see the upload's progress,
follow processing, read what Knowrix extracted, replace a document with a new version, and
delete it.

## What was built

| Piece | Where | What it does |
|---|---|---|
| Uploads with progress | `src/api/client.ts` (`upload`), `src/documents/uploads.tsx` | Several files at once, by button or drag and drop anywhere on the page; uploaded one after another, each with a progress bar; same token and refresh rules as other requests |
| Checks before sending | `src/documents/files.ts` | Unsupported types, empty files and files over 25 MB refused at once with the reason (the API still checks) |
| Documents list | `src/routes/Documents.tsx` | Rows open the document; paging (25 per page, kept in the address); live status; "Deleted …" after a deletion |
| Document page | `src/routes/DocumentPage.tsx` | Title, file, type and pages; the processing steps ("Reading the text", "Preparing it for questions") followed live; a failure's reason with "Read it again"; tabs for the text (headings, serif passages, page markers), the search pieces, and the versions (with the one answers use) |
| New versions | same | Upload with progress, checked first; the page and list refresh |
| Deletion | `src/components/ConfirmDialog.tsx` | A native modal dialog that says what is removed and that it cannot be undone; "Keep document" is focused first; Escape cancels |

Copy follows the design rules: actions keep their names ("Delete document" on the button and in
the dialog), statuses are words, and "search pieces" names chunks by what they do for the
person.

## Results

| Check | Result |
|---|---|
| Frontend tests | **25 passed** (10 new) |
| ESLint, types, build | clean |
| Browser, against the real API | upload with progress, "Reading…" to "Ready", text and 16 search pieces of a real 16 KB document, deletion through the dialog |

Found and fixed in the browser check:
- Long unbroken strings made the page wider than the window, so opening the dialog scrolled the
  page sideways. Passages now wrap long words.
- Search pieces showed the source file's line breaks in mid-sentence. They are now shown as
  paragraphs.
- A test caught "2.0 KB"; sizes drop trailing zeros.

Found in the backend, recorded as KI-094: Markdown code blocks lose their line breaks when read.

## Next

Frontend Phase 3: Ask (conversations, streamed answers, the evidence margin with highlighted
passages, "not found" answers).
