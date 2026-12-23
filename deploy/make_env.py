"""Create .env.production from .env.production.example with new random secrets (Phase 20).

    python deploy/make_env.py            # from the repository root

Never overwrites a value in an existing .env.production (it only appends secrets that a newer
example added) and never prints a secret. Standard library only,
so it runs on a server without the project's tools.
"""

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / ".env.production.example"
TARGET = ROOT / ".env.production"
PLACEHOLDER = "<generated>"


def main() -> int:
    if TARGET.exists():
        return add_missing()
    lines = []
    generated = []
    for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")
        if value == PLACEHOLDER and not line.lstrip().startswith("#"):
            # URL-safe characters only: no quoting problems in Compose, URLs or shells.
            line = f"{name}={secrets.token_urlsafe(48)}"
            generated.append(name)
        lines.append(line)
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    try:
        TARGET.chmod(0o600)  # readable by its owner only (no effect on Windows)
    except OSError:
        pass
    print(f"Wrote {TARGET.name} with new values for: {', '.join(generated)}")
    print("Edit KNOWRIX_CORS_ORIGINS (and, if you have one, KNOWRIX_ANTHROPIC_API_KEY) there.")
    return 0


def add_missing() -> int:
    """An existing file keeps every value; secrets added to the example since it was made
    (a newer release) are appended with new random values."""
    present = {
        line.partition("=")[0]
        for line in TARGET.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    added = []
    for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")
        if value == PLACEHOLDER and not line.lstrip().startswith("#") and name not in present:
            added.append(f"{name}={secrets.token_urlsafe(48)}")
    if not added:
        print(f"{TARGET.name} already exists and has every secret: nothing changed.")
        return 0
    with TARGET.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(f"{line}\n" for line in added))
    names = ", ".join(line.partition("=")[0] for line in added)
    print(f"{TARGET.name} already existed; added new values for: {names}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
