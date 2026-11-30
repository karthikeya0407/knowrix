# Project Status

_Last updated: 2026-11-30_

## Current phase

**Phase 0: Engineering Foundations & Environment Setup**: complete, awaiting gate approval.
Completion report: [phase-reports/PHASE_0_REPORT.md](phase-reports/PHASE_0_REPORT.md).

## Phase 0 checklist

### Environment

- [x] System check (hardware, OS, existing tools)
- [x] Docker Desktop + WSL 2 verified (`docker run --rm hello-world` succeeded)
- [x] PowerShell 7 installed and set as the Windows Terminal default
- [x] Python 3.12 and uv verified
- [x] Git configured (default branch `main`, private noreply commit email)
- [x] GitHub CLI installed and authenticated (HTTPS)
- [x] VS Code extensions installed: Python, Pylance, Ruff, Container Tools, Even Better TOML
- [x] VS Code workspace trusted

### Repository

- [x] Project folder created and initialised as a Git repository (now `C:\dev\knowrix`)
- [x] Python pinned to 3.12 (`.python-version`)
- [x] `.gitignore`, `.gitattributes`, `.vscode/settings.json` created
- [x] README and project-management docs created
- [x] First commit (`fb448ed`)
- [x] Public GitHub repository created and pushed:
      https://github.com/karthikeya0407/knowrix

### Learning (concept lessons)

- [x] Lesson 1: Traditional (keyword) search
- [x] Lesson 2: How LLMs work
- [ ] Lessons 3–7: deferred, taught just-in-time in the phase that builds each component
      (see TECHNICAL_DECISIONS TD-011)

| Deferred lesson | Taught in |
|---|---|
| 3: Embeddings and semantic search | Phase 4 |
| 4: Vector databases | Phase 4 |
| 5: Hybrid search and reranking | Phases 7–8 |
| 6: Evaluation | Phase 5 (retrieval metrics), Phase 11 (full framework) |
| 7: The full RAG picture and production readiness | Phase 1 (architecture), Phase 19 |

### Gate

- [x] Phase 0 verification run (2026-11-30)
- [x] Phase 0 completion report
- [ ] Approval: "PHASE COMPLETED — START NEXT PHASE"

## Development environment

Verified 2026-11-30.

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 10.0.26300 |
| CPU | AMD Ryzen 7 7445HS (6 cores / 12 threads) |
| RAM | 15.2 GB usable |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU, 6 GB, driver 610.91; AMD Radeon 740M (integrated) |
| Free disk | C: 33.2 GB, D: 99.9 GB, E: 99.9 GB (see KNOWN_ISSUES KI-001) |
| Shell | PowerShell 7.7.0 (Windows Terminal default profile) |
| Git | 2.56.1.windows.1 |
| Python | 3.12.10 (pinned via `.python-version`) |
| uv | 0.13.5 |
| GitHub CLI | 2.106.0 |
| Docker | Client 29.9.2, Compose v5.6.0, on WSL 2 (engine verified with `hello-world`) |
| WSL | Version 2, default distribution Ubuntu |
| VS Code | 1.143.0 |
| Node.js | v26.13.1 (needed in Phase 17) |

## Next milestone

Phase 1: System Architecture & Project Foundation, starting after gate approval.

**Resume point:** waiting for "PHASE COMPLETED — START NEXT PHASE". Uncommitted doc updates from
the Phase 0 report should be committed first.
