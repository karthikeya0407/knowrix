"""Which code is running, so a stored measurement can be repeated later."""

from pathlib import Path

from app.core.config import Settings

REPOSITORY = Path(__file__).resolve().parents[3]


def code_version(settings: Settings, repository: Path = REPOSITORY) -> dict[str, str | None]:
    """The app version and Git commit. Uncommitted changes are not noticed."""
    return {"version": settings.app_version, "commit": settings.git_commit or _commit(repository)}


def _commit(repository: Path) -> str | None:
    """The checked-out commit, read from the Git folder (no `git` command needed). None when
    there is none, e.g. in a container."""
    git = repository / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:12] or None
        reference = head.removeprefix("ref: ")
        file = git / reference
        if file.is_file():
            return file.read_text(encoding="utf-8").strip()[:12] or None
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(f" {reference}"):
                return line.split(" ", 1)[0][:12]
    except OSError:
        return None
    return None
