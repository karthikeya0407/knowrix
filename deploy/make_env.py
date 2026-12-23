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


# Names before 2026-12-23, when every production setting got a PROD_ name of its own.
OLD_NAMES = {
    "POSTGRES_PASSWORD": "PROD_POSTGRES_PASSWORD",
    "POSTGRES_USER": "PROD_POSTGRES_USER",
    "POSTGRES_DB": "PROD_POSTGRES_DB",
    "APP_DATABASE_PASSWORD": "PROD_APP_DATABASE_PASSWORD",
    "APP_DATABASE_USER": "PROD_APP_DATABASE_USER",
    "REDIS_PASSWORD": "PROD_REDIS_PASSWORD",
    "GRAFANA_ADMIN_PASSWORD": "PROD_GRAFANA_ADMIN_PASSWORD",
    "KNOWRIX_JWT_SECRET_KEY": "PROD_JWT_SECRET_KEY",
    "KNOWRIX_ANTHROPIC_API_KEY": "PROD_ANTHROPIC_API_KEY",
    "KNOWRIX_HTTP_PORT": "PROD_HTTP_PORT",
    "KNOWRIX_IMAGE_TAG": "PROD_IMAGE_TAG",
    "KNOWRIX_CORS_ORIGINS": "PROD_CORS_ORIGINS",
    "KNOWRIX_LOG_LEVEL": "PROD_LOG_LEVEL",
    "KNOWRIX_WORKER_CONCURRENCY": "PROD_WORKER_CONCURRENCY",
    "WEB_CONCURRENCY": "PROD_WEB_CONCURRENCY",
    "KNOWRIX_TRACING_EXPORTER": "PROD_TRACING_EXPORTER",
    "KNOWRIX_METRICS_OTLP_ENDPOINT": "PROD_METRICS_OTLP_ENDPOINT",
    "KNOWRIX_METRICS_ENDPOINT_ENABLED": "PROD_METRICS_ENDPOINT_ENABLED",
    "KNOWRIX_METRICS_TOKEN": "PROD_METRICS_TOKEN",
    "KNOWRIX_OUTSIDE_SUBNET": "PROD_OUTSIDE_SUBNET",
    "KNOWRIX_OUTSIDE_GATEWAY": "PROD_OUTSIDE_GATEWAY",
    "KNOWRIX_WEB_ADDRESS": "PROD_WEB_ADDRESS",
}


def rename_old_names() -> list[str]:
    """Rename settings written under the old names, keeping their values (the database keeps
    the password it was created with). Returns the names converted."""
    lines = TARGET.read_text(encoding="utf-8").splitlines()
    present = {line.partition("=")[0] for line in lines if "=" in line and not line.startswith("#")}
    converted = []
    for index, line in enumerate(lines):
        name, sign, value = line.partition("=")
        new = OLD_NAMES.get(name)
        if sign and not line.lstrip().startswith("#") and new and new not in present:
            lines[index] = f"{new}={value}"
            converted.append(name)
    if converted:
        TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return converted


def add_missing() -> int:
    """An existing file keeps every value: old names are converted, and secrets added to the
    example since it was made (a newer release) are appended with new random values."""
    converted = rename_old_names()
    if converted:
        print(f"Renamed {len(converted)} settings to their PROD_ names (values kept).")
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
        print(f"{TARGET.name} has every secret: no new ones added.")
        return 0
    with TARGET.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(f"{line}\n" for line in added))
    names = ", ".join(line.partition("=")[0] for line in added)
    print(f"{TARGET.name} already existed; added new values for: {names}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
