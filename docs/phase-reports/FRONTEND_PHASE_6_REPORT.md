# Frontend Phase 6 Report: Production

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Decision:** [TECHNICAL_DECISIONS TD-094](../TECHNICAL_DECISIONS.md)
- **Plan:** [FRONTEND_ROADMAP.md](../FRONTEND_ROADMAP.md)

## Goal

The web app in the production stack, at the same address as the API, with a strict content
security policy, tested end to end in a real browser, and reviewed for accessibility.

## What was built

| Piece | Where | What it does |
|---|---|---|
| Web image | `frontend/Dockerfile`, `frontend/.dockerignore` | Builds the app with Node 24 and serves it with nginx as an unprivileged user (91 MB) |
| Web server | `frontend/deploy/nginx.conf` | `/api` forwarded to the API (resolved per request, streaming unbuffered, 26 MB uploads); every other path is the app; hashed assets cached for a year, `index.html` never; the real client address from the server's proxy only; logs without query strings; `/healthz` |
| Headers | `frontend/deploy/security-headers.conf` | `Content-Security-Policy: default-src 'self'` with no inline code, no third parties, no framing; `X-Frame-Options`, `nosniff`, `no-referrer`, `Permissions-Policy`, HSTS |
| Stack | `docker-compose.prod.yml` | `web` is the only published port (127.0.0.1:8080), read-only, no capabilities, 128 MB; the API is no longer published and trusts forwarded addresses only from `web` |
| Smoke test | `deploy/smoke_test.py` | 3 new checks: the app is served, its content policy, any page address loads the app |
| Browser tests | `frontend/e2e/journey.spec.ts`, `playwright.config.ts` | The whole journey through the production stack with an accessibility scan per page; keyboard order and visible focus; headers of the app and the API |
| CI | `.github/workflows/ci.yml` | The browser tests run in the required "Production image and smoke test" job, right after the smoke test |

## Accessibility review

- **Automated:** axe (WCAG 2.1 A and AA rules) on eight pages in a real browser: public home,
  registration, documents (empty and with a document), document page, search, Ask, signed-in
  home. **No serious or critical problems.** The scan runs on every change.
- **Keyboard:** every control is reachable in order with Tab, and the focus outline (2 px, ink)
  is visible; checked by a browser test.
- **Contrast:** every text colour pair meets AA, the lowest being secondary text on the page
  background at 5.3:1 (table in TESTING_REPORT).
- **Built in from Phase 1:** real labels for every field (placeholders never replace them),
  statuses and verdicts in words (never colour alone), `role="alert"` for errors, live regions
  for answers and processing, tabs with arrow keys, a native modal dialog for deletion, reduced
  motion respected, headings in order.

## Found and fixed by the browser tests

1. **The first answer of a new conversation could vanish.** Two routes (`/ask` and `/ask/<id>`)
   meant moving to the new conversation's address rebuilt the page. Hidden when the saved answer
   came back from history; visible when the answer failed (as without an API key). Now one
   route with an optional part.
2. **The same answer could be cleared** when its error arrived in the same render as the new
   address; an answer now remembers which conversation it belongs to.
3. **Page loads used up login attempts:** refreshing a session counted against the login limit
   (10 a minute per address), so reloading or opening tabs could lock a person out. Refreshing
   has its own limit (60 a minute) now; refresh tokens cannot be guessed.
4. Signing out no longer leaves an unhandled error when the logout request fails.

Bug 1 had passed every unit test: the fake API returned the saved answer, which hid the loss. It
took a real browser against the real stack, with a real failure, to show it. After the fixes the
browser tests passed five runs in a row.

## Results

| Check | Result |
|---|---|
| Frontend unit tests | **52 passed** |
| Backend tests | **514 passed** |
| Smoke test through the web server | **16 of 16** |
| Browser tests | **3 passed**; 5 of 5 consecutive runs |
| Accessibility scan | 0 serious or critical problems on 8 pages |

## The frontend, complete

Six phases: the foundation with cookie sessions, documents, Ask with the evidence margin, search
and the home page, evaluation and operations for administrators, and production. Next: the final
benchmarking and the engineering report.
