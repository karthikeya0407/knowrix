# Frontend Phase 1 Report: Foundation

- **Date:** 2026-12-23
- **Built by:** Claude (the user's instruction of 2026-12-20: build, test and commit each phase)
- **Decision:** [TECHNICAL_DECISIONS TD-093](../TECHNICAL_DECISIONS.md)
- **Plan and design system:** [FRONTEND_ROADMAP.md](../FRONTEND_ROADMAP.md)

## Goal

The base every later frontend phase builds on: a working toolchain on this computer, the
design system, a typed and secure way to call the API, sign-in and registration, the signed-in
app shell, one real page (documents), tests and CI.

## What was built

| Piece | Where | What it does |
|---|---|---|
| Toolchain | `frontend/package.json`, `vite.config.ts`, `eslint.config.js` | Vite 8, React 19, TypeScript 5.9, Tailwind 4, Vitest, ESLint; dev proxy `/api` → `127.0.0.1:8001` |
| Design system | `src/index.css`, FRONTEND_ROADMAP.md | Colour, type and layout tokens; the "two voices" rule (interface in Atkinson Hyperlegible Next, document text in Newsreader with a highlighter mark) |
| API client | `src/api/client.ts`, `src/api/endpoints.ts` | Access token in memory; one shared refresh and one retry after a 401; every failure as an `ApiError` with the API's code, message and request ID |
| API types | `src/api/schema.ts`, `scripts/check-api-types.mjs` | Generated from the committed OpenAPI contract; CI fails if out of date |
| Sessions | `src/auth/session.tsx`; backend `endpoints/auth.py` | Cookie sessions: the refresh token in an `HttpOnly`, `SameSite=Strict` cookie, never visible to page scripts; a reload restores the session |
| Pages | `src/routes/` | Sign-in and registration (beside an example answer with highlighted sources), the app shell, the documents list with upload and live status, a not-found page |
| Tests | `src/api/client.test.ts`, `src/routes/pages.test.tsx` | 15 tests with a fake API |
| CI | `.github/workflows/ci.yml` job "Frontend" | API types check, ESLint, types, tests, build, `npm audit` |
| Dev servers | `.claude/launch.json` | The API (inline jobs, stand-in model) and the web app, for checking in the browser |

## Design, checked against generic defaults

The plan was written first and reviewed (FRONTEND_ROADMAP.md "Checked against generic
defaults"): no cream paper, no gradient accent, no shadowed card grid, no monospace labels, no
icon-only rail. The one bold element is the highlighter on quoted document text; it will carry
the Ask page's evidence margin in F3.

## Results

| Check | Result |
|---|---|
| Frontend tests | **15 passed** |
| ESLint, types, API types, build | clean; 114 kB compressed script, 15 kB CSS |
| `npm audit` | 0 vulnerabilities |
| Backend after the cookie change | **513 passed**; API contract updated (additive) |
| Browser, against the real API | registration (a short password refused before sending), automatic sign-in, upload read to "Ready", reload kept the session, `document.cookie` and storage contain no token, sign-out ended the session; desktop and phone widths |

Found and fixed during the browser check: the API launch needed the selector event loop on
Windows (KI-011); the upload message claimed "reading it now" after the status already said
Ready (now the status column speaks); the phone header stacked too tall (now one row).

## Problems on the way

- Smart App Control blocked the template's linter (oxlint) — replaced by ESLint (KI-092).
- The template's TypeScript 7 is not supported yet by openapi-typescript and typescript-eslint
  — TypeScript 5.9.
- Testing Library's automatic cleanup needs Vitest globals — cleanup registered in the setup
  file.

## Required checks

With the user's approval, `main` now requires eight checks before merging: the six backend
checks plus "Frontend" and "Production image and smoke test".

## Next

Frontend Phase 2: Documents (upload progress, document detail with versions, text and chunks,
new versions, deletion).
