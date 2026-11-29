# Known Issues

Bugs, risks and technical debt. Each item has a status: **Open**, **Mitigated** or **Resolved**.

## Environment and risks

### KI-001: Low free disk space

- **Status:** Open
- **Detail:** 32.6 GB free on C: at Phase 0 start. Docker images, PyTorch, ML models and Docker's
  virtual disk will need roughly 15–25 GB over the project, and Docker's disk does not shrink
  automatically.
- **Action:** Free space to ~50 GB before Phase 2.

### KI-002: Several Python versions installed

- **Status:** Mitigated
- **Detail:** Python 3.12.10, 3.15.1 (uv-managed) and 3.15.2 are installed. The `py` launcher
  defaults to 3.15.
- **Mitigation:** `.python-version` pins 3.12; project code always runs via `uv run`
  (TECHNICAL_DECISIONS TD-001).

### KI-003: Celery does not officially support Windows

- **Status:** Mitigated (by design)
- **Mitigation:** Celery workers run in Linux containers (TD-009).

### KI-004: PostgreSQL full-text ranking is not true BM25

- **Status:** Open, to be investigated in Phase 6
- **Detail:** `ts_rank` / `ts_rank_cd` do not implement BM25's term-frequency saturation and
  document-length normalisation.
- **Action:** Compare PostgreSQL full-text search with a true BM25 implementation on the golden
  dataset and record the result.

## Bugs

None yet.

## Technical debt

None yet.
