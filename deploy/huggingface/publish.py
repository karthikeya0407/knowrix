"""Assemble the Hugging Face Space repository and push it.

    python deploy/huggingface/publish.py --stage <folder>              # assemble only
    python deploy/huggingface/publish.py --push <user>/<space> [--stage <folder>]

The Space repository holds this folder's Dockerfile, entrypoint, nginx config and README at its
root, beside the backend's code and the frontend's source: no tests, no .env files, no binaries
(Hugging Face rejects binary files pushed without LFS; the fonts come from npm while building).
Pushing uses git, so the credentials come from Git Credential Manager: the first push asks for
your Hugging Face username and an access token in its own window, never here.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SPACE_FILES = ["Dockerfile", "entrypoint.sh", "nginx.conf", "README.md"]
BACKEND = ["app", "alembic", "alembic.ini", "pyproject.toml", "uv.lock"]
FRONTEND_SKIP = {"node_modules", "dist", "test-results", "playwright-report", ".vite"}
NEVER = {"__pycache__", ".pytest_cache", ".ruff_cache"}
BINARY = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".onnx", ".bin"}


def _ignore(directory: str, names: list[str]) -> set[str]:
    skipped = {n for n in names if n in NEVER or n.startswith(".env") or Path(n).suffix in BINARY}
    if Path(directory).resolve() == (ROOT / "frontend").resolve():
        skipped |= FRONTEND_SKIP & set(names)
    return skipped


def stage(target: Path) -> Path:
    """Copy everything the Space builds from into `target` (emptied first)."""
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for name in SPACE_FILES:
        # Unix line endings: the entrypoint runs under bash in the container.
        text = (HERE / name).read_text(encoding="utf-8").replace("\r\n", "\n")
        (target / name).write_text(text, encoding="utf-8", newline="\n")
    for name in BACKEND:
        source = ROOT / "backend" / name
        if source.is_dir():
            shutil.copytree(source, target / "backend" / name, ignore=_ignore)
        else:
            (target / "backend").mkdir(exist_ok=True)
            shutil.copy2(source, target / "backend" / name)
    shutil.copytree(ROOT / "frontend", target / "frontend", ignore=_ignore)
    return target


SPACE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*")


def push(folder: Path, space: str) -> None:
    """Commit the staged folder and push it as the Space's main branch."""
    if not SPACE_NAME.fullmatch(space):
        raise SystemExit(f"Not a Space name (expected user/space): {space!r}")
    executable = shutil.which("git")
    if executable is None:
        raise SystemExit("git is not installed")

    def git(*args: str) -> None:
        # A fixed program and arguments; the only outside input, the Space name, is checked above.
        subprocess.run([executable, "-C", str(folder), *args], check=True)  # noqa: S603

    git("init", "-q", "-b", "main")
    git("add", "-A")
    git(
        "-c",
        "user.name=Knowrix deploy",
        "-c",
        "user.email=deploy@users.noreply.huggingface.co",
        "commit",
        "-q",
        "-m",
        "Deploy Knowrix",
    )
    git("push", "--force", f"https://huggingface.co/spaces/{space}", "main")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", type=Path, help="folder to assemble the Space in")
    parser.add_argument("--push", metavar="USER/SPACE", help="push to this Hugging Face Space")
    args = parser.parse_args(argv)
    if not args.stage and not args.push:
        parser.error("give --stage, --push, or both")
    folder = stage(args.stage or Path(tempfile.mkdtemp(prefix="knowrix-space-")) / "space")
    files = sum(1 for p in folder.rglob("*") if p.is_file())
    print(f"Staged {files} files in {folder}")
    if args.push:
        push(folder, args.push)
        print(f"Pushed. Hugging Face is building https://huggingface.co/spaces/{args.push}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
