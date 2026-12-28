# Frontend Phase 3 Report: Ask

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Plan:** [FRONTEND_ROADMAP.md](../FRONTEND_ROADMAP.md)

## Goal

The page Knowrix exists for: ask a question, watch the answer arrive, and check every statement
against the exact passage it came from, or be told plainly that your documents do not say.

## What was built

| Piece | Where | What it does |
|---|---|---|
| Streaming client | `src/api/client.ts` (`streamEvents`, `parseEvent`) | POSTs the question and reads the server-sent events as they arrive (fetch with a reader, since EventSource cannot send a body or a token); errors before the stream are normal API errors; one refresh and retry after a 401 |
| Chat calls | `src/api/endpoints.ts` (`ask`, `listConversations`, `listMessages`) | `sources`, `delta`, `citation`, `done` and `error` events turned into handlers |
| Answer drawing | `src/ask/Answer.tsx` | The answer with a citation number after each supported statement (from segments, or from stored positions for history); unsupported statements of a partly supported answer underlined with dots; notes for unverified answers and for conflicts between documents |
| The evidence margin | same | One card per citation: document, page or section, and the passage in the documents' serif with the quoted words under the highlighter; pointing at a citation number lights up its card and back; a source deleted or replaced since is marked |
| "Not found" | same | A dashed outline in graphite with the reason in plain words and the words that matched nothing, never a red error |
| Ask page | `src/routes/Ask.tsx` | Conversations (a list on wide screens, a fold-out on narrow ones), the thread, the pinned question box (Enter to ask, Shift+Enter for a new line, a character count near the limit, "Stop answering"), "Searching your documents…" then the text as it is written; a new conversation's address follows the first answer; asking one document from its page ("Ask about this document") |

Ask is now the first section in the rail and the page after sign-in.

## Results

| Check | Result |
|---|---|
| Frontend tests | **35 passed** (10 new) |
| ESLint, types, build | clean |
| Browser, real API, stand-in model | streamed answer with its highlighted passage in the margin; two "not found" answers; history after a reload; the citation and passage light up together |

Found and fixed in the browser check: the question showed twice (page title and thread); a new
answer could stay hidden behind the pinned question box.

CI also caught a flaky backend test (`test_a_request_returns_its_connection_before_background_work_starts`):
it counts open database connections, and since Phase 17 the health monitor's first check could
hold one at that moment. The test now runs without the monitor, which it does not test.

## Not checked yet

Real Claude answers (KI-095): long answers, several citations per sentence, partly supported
answers and conflicts are covered by tests with recorded answers, but have not been seen with
the real model, which needs the user's API key.

## Next

Frontend Phase 4: Search (the four retrievers side by side, with scores and filters).
