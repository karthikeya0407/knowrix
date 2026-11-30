# Project Status

_Last updated: 2026-11-29_

## Current phase

**Phase 0: Engineering Foundations & Environment Setup**, in progress.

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

- [x] Project folder `C:\dev\rag-platform` created and initialised as a Git repository
- [x] Python pinned to 3.12 (`.python-version`)
- [x] `.gitignore`, `.gitattributes`, `.vscode/settings.json` created
- [x] README and project-management docs created
- [x] First commit (`fb448ed`)
- [x] Public GitHub repository created and pushed:
      https://github.com/karthikeya0407/rag-platform

### Learning (concept lessons)

- [x] Lesson 1: Traditional (keyword) search
- [x] Lesson 2: How LLMs work
- [ ] Lesson 3: Embeddings and semantic search
- [ ] Lesson 4: Vector databases
- [ ] Lesson 5: Hybrid search and reranking
- [ ] Lesson 6: Evaluation
- [ ] Lesson 7: The full RAG picture and production readiness
- [ ] Architecture overview reviewed

### Gate

- [ ] Phase 0 verification run
- [ ] Phase 0 completion report
- [ ] Approval: "PHASE COMPLETED — START NEXT PHASE"

## Development environment

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 10.0.26300 |
| CPU | AMD Ryzen 7 7445HS (6 cores / 12 threads) |
| RAM | 15.2 GB usable |
| GPU | NVIDIA GeForce RTX 4050 Laptop GPU; AMD Radeon 740M (integrated) |
| Free disk (C:) | 32.6 GB at Phase 0 start (see KNOWN_ISSUES KI-001) |
| Shell | PowerShell 7.7.0 (Windows Terminal default profile) |
| Git | 2.56.1.windows.1 |
| Python | 3.12.10 (pinned via `.python-version`) |
| uv | 0.13.5 |
| GitHub CLI | 2.106.0 |
| Docker | Docker Desktop on WSL 2; engine verified, version not yet recorded |
| WSL | Version 2, default distribution Ubuntu |
| VS Code | Installed; version not yet recorded |
| Node.js | Installed; version not yet recorded (needed in Phase 17) |

## Deferred checks

| Check | Needed by |
|---|---|
| `nvidia-smi` (driver, CUDA version, GPU memory) | Phase 4 (CPU vs GPU embeddings) |
| Free disk space ≥ ~50 GB | Before Phase 2 |
| `docker version`, `code --version`, `node --version` recorded | Phase 0 completion report |

## Next milestone

Finish Phase 0: concept lessons 3–7, verification run, completion report.

**Resume point:** restart the concept lessons from Lesson 1 (user's request, to review before
continuing to Lesson 3). First, commit this status update.
