# Frontend Roadmap

The browser app for Knowrix (ROADMAP.md Phase 17: React, TypeScript, Tailwind; chat, documents
and evaluation views). Built after the 20 backend phases, by Claude, phase by phase like the
backend: each phase is tested, documented, reviewed in a pull request and merged only when CI
passes. Decision: TECHNICAL_DECISIONS TD-093.

## Phases

| # | Phase | Deliverable | Status |
|---|---|---|---|
| F1 | Foundation | Toolchain, design system, typed API client, sign-in with an HttpOnly refresh cookie, app shell, documents list, tests and CI | Complete (2026-12-23) |
| F2 | Documents | Upload with progress, processing status, document detail (versions, text, chunks), new versions, deletion | Complete (2026-12-23) |
| F3 | Ask | Conversations, streamed answers, the evidence margin (every cited passage beside the answer), "not found" answers, history | Complete (2026-12-23) |
| F4 | Search and home | The four retrievers side by side, scores and filters; the home page (public, and signed in), asked for by the user | Complete (2026-12-23) |
| F5 | Evaluation and administration | Question sets, runs, comparisons, jobs and dead letters (administrators) | Complete (2026-12-23) |
| F6 | Production | The app in the production stack (static files behind the same address as the API), content security policy, browser tests, accessibility review | Complete (2026-12-23) |

## The product, for design

- **Subject:** your own documents (policies, contracts, handbooks, research), and answers to
  questions about them that always show the exact passages they came from, or say plainly that
  the documents do not answer.
- **Audience:** people who must be able to trust and check an answer before acting on it.
- **Primary job:** ask, then verify. The proof matters as much as the answer.

## Design system

### Principle: two voices

The interface speaks in a clear sans-serif; **your documents speak in a serif**, and every
passage quoted from a document is marked like a highlighter on paper. Whatever is on screen,
you can tell at a glance what Knowrix says and what your documents say. The highlighter mark
is the one bold element; everything around it stays quiet.

### Colour

| Name | Hex | Use |
|---|---|---|
| Paper | `#F3F5F7` | page background (cool, not cream) |
| Sheet | `#FFFFFF` | surfaces that hold document text, forms |
| Ink | `#18232F` | text, primary buttons |
| Graphite | `#5B6773` | secondary text (5.3:1 on Paper) |
| Rule | `#D5DBE1` | hairlines between areas |
| Highlighter | `#F4E04D` | behind quoted document text only |
| Proof | `#1D6B57` | evidence states: processed, grounded, matched |
| Red pencil | `#B3261E` | errors and destructive actions only |

"Not found in your documents" is not an error: it is drawn as an absence (a dashed outline in
Graphite), never in red.

### Type

- **Atkinson Hyperlegible Next** (variable): the interface. Designed for legibility, which fits
  a product about reading carefully.
- **Newsreader** (variable): document text and quotes only, slightly larger and with more line
  height than the interface text.
- Scale (1.25): 13, 15 (body), 19, 24, 30 px. Sentence case everywhere; no all-caps labels.
- Lines of document text at most 68 characters.

Both fonts are installed as packages and served with the app: no request goes to a font CDN.

### Layout

```
┌──────────┬──────────────────────────────────────────────┐
│ Knowrix  │  Documents                                   │
│          │                                              │
│ Ask      │  page content, left-aligned, max 72rem       │
│ Documents│                                              │
│ Search   │                                              │
│          │                                              │
│ you@…    │                                              │
│ Sign out │                                              │
└──────────┴──────────────────────────────────────────────┘
```

A narrow rail with plain text labels (no icon-only navigation); a rail entry appears only once
its phase is built. Content is left-aligned. Areas are separated by background (Sheet on Paper)
and hairlines, not by shadows or rounded cards. Radius: 4 px on controls, none on sheets of
document text.

Sign-in opens with the most characteristic thing in Knowrix: a real-looking answer with its
highlighted source passage beside it, next to the form.

### Checked against generic defaults

| First idea | Why it was generic | Changed to |
|---|---|---|
| Warm cream paper with a serif display face | the commonest generated look | cool grey-blue paper; the serif only for document text, as a meaning, not decoration |
| A gradient brand accent | decoration without meaning | no brand accent; the only strong colour (highlighter) marks evidence |
| Rounded cards with soft shadows for every list item | the SaaS card kit | rows on a sheet with hairlines; no shadows |
| Monospace labels for scores and IDs | template chrome | tabular figures of the interface font |
| Icons in the rail | icon-only navigation hides meaning | text labels |

### Interface rules

- Buttons say what happens ("Sign in", "Upload document", "Delete document"); the same action
  keeps its name in confirmations.
- Errors say what went wrong and what to do, using the API's message, and show the request ID
  for support.
- Empty screens invite the next action ("Upload your first document").
- Motion only in answer to an action (a panel opening, an upload finishing); reduced motion
  respected.
- Keyboard focus always visible; every control reachable by keyboard; colour never the only
  signal.

## Security in the browser

- The access token lives in memory only (never `localStorage`); the refresh token lives in an
  `HttpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth` (backend change in F1), so page
  scripts can never read it. A reload restores the session through the cookie.
- The app and the API share one address (Vite's proxy in development, the production proxy in
  F6), so no CORS and no third-party requests.
- API types are generated from the committed OpenAPI contract (`backend/tests/contract/
  openapi.json`); CI fails if they are out of date, so the frontend and backend cannot drift
  apart silently.
