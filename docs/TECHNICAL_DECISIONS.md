# Technical Decisions

Each decision records what was chosen, what else was considered, and why. A decision is changed
only with a new entry that explains the reason and the migration impact.

## TD-001: Python 3.12, pinned per project

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Use Python 3.12, pinned with `.python-version` (`uv python pin 3.12`).
- **Alternatives:** Python 3.13; Python 3.15 (installed, and the `py` launcher's default).
- **Reason:** 3.12 has the widest, most stable support across PyTorch, sentence-transformers,
  Celery and Ragas. 3.15 was released weeks ago and ML libraries may not support it yet. Pinning
  makes the project independent of whichever Python a machine defaults to.
- **Consequence:** Always run project code with `uv run`, not bare `python` or `py`.

## TD-002: uv for Python, virtual environments and dependencies

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Use uv to manage the Python version, virtual environment and dependencies, with
  a lockfile.
- **Alternatives:** pip + venv + pip-tools; Poetry; Conda.
- **Reason:** One fast tool; the lockfile gives reproducible installs locally, in Docker and in CI.

## TD-003: Project location `C:\dev\knowrix`

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Keep the repository at a short path outside OneDrive-synced folders.
- **Reason:** Avoids Windows path-length errors (e.g. `node_modules`) and file locking or
  corruption caused by cloud sync.

## TD-004: LF line endings in the repository

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** `.gitattributes` stores text files with LF; `.ps1`, `.bat`, `.cmd` keep CRLF;
  binary formats are marked `binary`. VS Code saves new files with LF (`files.eol`).
- **Reason:** Code runs in Linux containers and Linux CI runners, where CRLF breaks shell scripts.
  Marking PDF/DOCX as binary prevents Git from corrupting test documents.

## TD-005: Default branch `main`

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** `git config --global init.defaultBranch main`.
- **Reason:** Matches GitHub's default and avoids `master`/`main` mismatches.

## TD-006: Private commit email

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Commits use the GitHub noreply address; GitHub email privacy and push protection
  are enabled.
- **Reason:** The repository will be public, and commit metadata is visible to anyone.

## TD-007: PowerShell 7 as the default shell

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Use PowerShell 7 (Windows Terminal default profile) instead of Windows
  PowerShell 5.1.
- **Reason:** UTF-8 by default (5.1 writes UTF-16 on redirection), `&&` / `||` operators, and a
  `RemoteSigned` execution policy that allows local scripts such as virtual environment activation.

## TD-008: Ruff for linting and formatting

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** Ruff formats Python on save and organises imports. Maximum line length: 100.
- **Alternatives:** Black + isort + Flake8.
- **Reason:** One fast tool replacing several; widely adopted.

## TD-009: Infrastructure services run in Docker

- **Date:** 2026-11-29 (Phase 0)
- **Decision:** PostgreSQL, Redis, Celery workers, Prometheus and Grafana run as containers via
  Docker Compose; none are installed natively.
- **Reason:** Reproducible across machines and identical to deployment. Celery does not officially
  support Windows, so its workers must run in Linux containers.

## TD-010: Single PostgreSQL database for relational, vector and keyword data (planned)

- **Date:** 2026-11-29 (Phase 0). To be confirmed in Phases 1 and 4.
- **Decision:** PostgreSQL with pgvector for vectors and built-in full-text search for keywords.
- **Alternatives:** A dedicated vector database (e.g. Qdrant, Weaviate) plus Elasticsearch/OpenSearch.
- **Reason:** Fewer moving parts; permission filtering happens in the same SQL query as retrieval.
- **Known trade-off:** PostgreSQL's `ts_rank` is not true BM25 (see KNOWN_ISSUES KI-004).

## TD-011: Concept lessons taught just-in-time

- **Date:** 2026-11-30 (Phase 0)
- **Decision:** Phase 0 lessons 3–7 (embeddings, vector databases, hybrid search and reranking,
  evaluation, production readiness) move into the phases that build each component.
- **Reason:** The user chose to start building the backend; each concept is easier to learn when
  it is immediately implemented. Every phase already begins with its concepts.

## TD-012: Project name Knowrix

- **Date:** 2026-11-30 (Phase 1)
- **Decision:** The product is named **Knowrix**. GitHub repository `karthikeya0407/knowrix`,
  local folder `C:\dev\knowrix`, backend package `knowrix-backend`.
- **Previous name:** `rag-platform`. GitHub redirects the old repository URL to the new one.
- **Reason:** A distinct product name for the portfolio, chosen while the project was small,
  so the rename touched only a few files.

## Pending decisions

| Topic | Decide in |
|---|---|
| GitHub repository visibility (public or private) | Phase 0 |
| CPU vs GPU for embeddings and reranking | Phase 4 |
| Sparse retrieval implementation (PostgreSQL FTS vs true BM25) | Phase 6 |
| LLM provider and model | Phase 10 |
| Trace storage backend (e.g. Grafana Tempo, Jaeger) | Phase 13 |
| Hosting provider | Phase 19 |
