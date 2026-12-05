# Known Issues

Bugs, risks and technical debt. Each item has a status: **Open**, **Mitigated** or **Resolved**.

## Environment and risks

### KI-001: Low free disk space

- **Status:** Open
- **Detail:** 33.2 GB free on C: (2026-11-30). Docker images, PyTorch, ML models and Docker's
  virtual disk will need roughly 15–25 GB over the project, and Docker's disk does not shrink
  automatically. Drives D: and E: each have 99.9 GB free.
- **Action:** Before backend Phase 2, either free C: to ~50 GB or move Docker Desktop's disk image to D:
  (Docker Desktop → Settings → Resources → Advanced → Disk image location).

### KI-002: Several Python versions installed

- **Status:** Mitigated
- **Detail:** Python 3.12.10, 3.15.1 (uv-managed) and 3.15.2 are installed. The `py` launcher
  defaults to 3.15.
- **Mitigation:** `.python-version` pins 3.12 (repository root and `backend/`); project code
  always runs via `uv run` (TECHNICAL_DECISIONS TD-001, TD-014). On 2026-11-30 the backend
  virtual environment was found on 3.15.1 and rebuilt on the python.org 3.12.10.

### KI-003: Celery does not officially support Windows

- **Status:** Mitigated (by design)
- **Mitigation:** Celery workers run in Linux containers (TD-009).

### KI-004: PostgreSQL full-text ranking is not true BM25

- **Status:** Open, to be investigated in Phase 6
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
- **Mitigation:** Run tools as `uv run python -m <tool>` (TD-016). `ruff.exe` is not blocked.
- **Watch for:** New native packages in later phases (PyTorch, sentence-transformers,
  psycopg). Test their import as soon as they are added.

### KI-006: Old project folder still on disk

- **Status:** Open
- **Detail:** `C:\dev\rag-platform` is the copy from before the rename to Knowrix. It could not be
  renamed while in use, so the repository was re-cloned into `C:\dev\knowrix`.
- **Action:** Delete `C:\dev\rag-platform` once nothing has it open. All work is in
  `C:\dev\knowrix` and on GitHub.

## Bugs

None known.

## Technical debt

### KI-007: 500 responses have no `X-Request-ID` header

- **Status:** Open (low impact)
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
