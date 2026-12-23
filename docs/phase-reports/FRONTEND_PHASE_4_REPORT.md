# Frontend Phase 4 Report: Search and home

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Plan:** [FRONTEND_ROADMAP.md](../FRONTEND_ROADMAP.md)

## Goal

Search: find passages without asking for an answer, and see how each way of searching ranks
them. Home (added at the user's request during this phase): a home page at `/`, public for
visitors and personal for members.

## What was built

| Piece | Where | What it does |
|---|---|---|
| Search page | `src/routes/Search.tsx` | Four ways named for what they do ("Best match", which answers use; "By meaning"; "Exact words"; "Meaning and words"); one way at a time, where each result says where the other ways placed it, or all four side by side, where pointing at a passage outlines it in every column; filters by document and file type; 5, 10 or 20 results; searched words highlighted; the whole search kept in the address (shareable, back button) |
| Search calls | `src/api/endpoints.ts` (`search`) | Four modes over the API's three search endpoints |
| Public home page | `src/routes/Landing.tsx` | "Answers you can check." beside the example answer with its highlighted sources; how it works (upload, ask, check); what happens when your documents do not say; what happens to your documents, including that passages are sent to Claude to write an answer; sign-up and sign-in |
| Signed-in home page | `src/routes/Home.tsx` | A question box that opens Ask and asks at once; the five most recent conversations; how many documents are ready, being read, or could not be read (with links) |
| Routing | `src/app.tsx` | `/` shows the public page or the home page depending on the session; "Home" leads the rail; sign-in opens the home page |

The public page follows the design plan's rules: no invented statistics or testimonials, no
gradient banner, no grid of identical cards; the example answer's highlighter is the one bold
element, and every claim on the page is true of the product today.

## Results

| Check | Result |
|---|---|
| Frontend tests | **44 passed** (9 new) |
| ESLint, types, build | clean |
| Browser, real API | Search in both views; the public page at desktop and phone widths; sign-in to home; a question from home answered once on Ask |

Found and fixed in the browser check: a handed-over question was cancelled by React's
development double mount; a cited passage repeated itself when the quote and passage differed in
line breaks; the public page repeated its first paragraph.

## Next

Frontend Phase 5: evaluation and administration (question sets, runs, comparisons, jobs and dead
letters, for administrators).
