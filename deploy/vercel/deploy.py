"""Publish Knowrix's pages on Vercel, with /api forwarded to this PC's Cloudflare tunnel.

    python deploy/vercel/deploy.py --project <name> [--stage-only]

Vercel's free plan serves the built web app at https://<name>.vercel.app and forwards every /api
request to the production stack on this PC (through the tunnel of the Compose profile "tunnel"),
so visitors keep one address, cookies stay first-party, and the server never needs a host of its
own. The tunnel's address changes when it restarts: run this again to point Vercel at the new one.

Needs the Vercel CLI logged in once (`npx vercel login`, in your own terminal: the login happens in
the browser, and the token stays in the CLI's own store). The tunnel's address goes only into the
deployed configuration, never into the repository.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
VERCEL_CLI = "vercel@69.10.0"
PROJECT = re.compile(r"[a-z0-9][a-z0-9-]{1,98}[a-z0-9]")
TUNNEL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def _run(*args: str, cwd: Path | None = None, capture: bool = False) -> str:
    executable = shutil.which(args[0])
    if executable is None:
        raise SystemExit(f"{args[0]} is not installed")
    # Fixed programs; the only outside inputs (project name, tunnel address) are checked first.
    # Captured output includes the error stream: that is where docker logs puts cloudflared's.
    result = subprocess.run(  # noqa: S603
        [executable, *args[1:]],
        cwd=cwd,
        check=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
        text=True,
    )
    return result.stdout if capture else ""


def tunnel_address() -> str:
    """The tunnel's current address, from its container's log (the newest one)."""
    log = _run("docker", "logs", "knowrix-prod-tunnel-1", capture=True)
    found = TUNNEL.findall(log)
    if not found:
        raise SystemExit("No tunnel address: start the stack with --profile tunnel first.")
    return found[-1]


def security_headers() -> list[dict[str, str]]:
    """The same headers nginx sends (frontend/deploy/security-headers.conf)."""
    text = (FRONTEND / "deploy" / "security-headers.conf").read_text(encoding="utf-8")
    return [
        {"key": key, "value": value}
        for key, value in re.findall(r'^add_header\s+(\S+)\s+"([^"]*)"', text, re.MULTILINE)
    ]


def config(backend: str) -> dict[str, object]:
    return {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        "rewrites": [
            # The API lives on this PC; Vercel forwards to it, so the browser sees one origin.
            {"source": "/api/:path*", "destination": f"{backend}/api/:path*"},
            # Every other path is a page of the app.
            {"source": "/((?!assets/).*)", "destination": "/index.html"},
        ],
        "headers": [
            {"source": "/(.*)", "headers": security_headers()},
            {
                "source": "/assets/(.*)",
                "headers": [
                    {"key": "Cache-Control", "value": "public, max-age=31536000, immutable"}
                ],
            },
        ],
    }


def stage(project: str, backend: str) -> Path:
    """Build the app and lay out the folder Vercel publishes, named after the project."""
    _run("npm", "run", "build", cwd=FRONTEND)
    folder = Path(tempfile.mkdtemp(prefix="knowrix-vercel-")) / project
    shutil.copytree(FRONTEND / "dist", folder)
    (folder / "vercel.json").write_text(json.dumps(config(backend), indent=2), encoding="utf-8")
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="the Vercel project: <name>.vercel.app")
    parser.add_argument("--stage-only", action="store_true", help="build and stage, no deploy")
    args = parser.parse_args(argv)
    if not PROJECT.fullmatch(args.project):
        parser.error("project names use lowercase letters, digits and hyphens (3 to 100)")
    backend = tunnel_address()
    folder = stage(args.project, backend)
    print(f"Staged {sum(1 for p in folder.rglob('*') if p.is_file())} files in {folder}")
    if not args.stage_only:
        _run("npx", "--yes", VERCEL_CLI, "deploy", "--prod", "--yes", cwd=folder)
        print(
            f"Published. Pages at https://{args.project}.vercel.app (Vercel shows the final name)."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
