"""Check a running deployment end to end (Phase 20): health, readiness, security headers, hidden
docs, registration, login, an upload processed by the worker, four searches, an answer (or a
clean 503 without an API key), deletion and logout.

    python deploy/smoke_test.py http://127.0.0.1:8080

Standard library only, so it runs on a server or in CI without the project's tools. Exits 1 on
the first failed check. It creates one throwaway account (smoke-<random>@example.com) and
deletes the document it uploads.
"""

import json
import secrets
import sys
import time
import urllib.error
import urllib.request
import uuid

GUIDE = (
    "# Travel guide\n\nBusiness class tickets need approval from a director.\n\n"
    "Economy tickets are booked by the travel desk.\n"
)


class Client:
    def __init__(self, base: str) -> None:
        if not base.startswith(("http://", "https://")):
            raise SystemExit("the address must start with http:// or https://")
        self.base = base.rstrip("/")
        self.token = ""

    def request(self, method: str, path: str, body=None, files=None, expect=(200,)):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        data = None
        if files:
            boundary = uuid.uuid4().hex
            name, content = files
            data = (
                (
                    f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="file"; filename="{name}"\r\nContent-Type: text/markdown\r\n\r\n'
                ).encode()
                + content
                + f"\r\n--{boundary}--\r\n".encode()
            )
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        # The address is checked to be http(s) in __init__.
        request = urllib.request.Request(self.base + path, data, headers, method=method)  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                status, raw, response_headers = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, raw, response_headers = error.code, error.read(), error.headers
        if status not in expect:
            raise AssertionError(f"{method} {path}: {status}, expected {expect}: {raw[:300]!r}")
        text = raw.decode("utf-8", "replace")
        try:
            payload = json.loads(text) if text else None
        except json.JSONDecodeError:
            payload = text
        return status, payload, response_headers


def check(name: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{name} {detail}".strip())
    print(f"ok  {name}")


def main(base: str) -> int:
    client = Client(base)
    _, health, headers = client.request("GET", "/api/v1/health")
    check("liveness", health["status"] == "ok")
    check("security headers", headers.get("X-Content-Type-Options") == "nosniff")
    check("no server banner", "uvicorn" not in (headers.get("Server") or "").lower())
    _, ready, _ = client.request("GET", "/api/v1/health/ready")
    check("readiness: database and queue", ready["status"] == "ready", json.dumps(ready))
    client.request("GET", "/api/v1/openapi.json", expect=(404,))
    check("interactive API docs hidden in production", True)
    _, page, page_headers = client.request("GET", "/")
    check("the web app is served", isinstance(page, str) and '<div id="root">' in page)
    check(
        "the web app has a strict content security policy",
        "default-src 'self'" in (page_headers.get("Content-Security-Policy") or ""),
    )
    _, _, deep = client.request("GET", "/documents/some-page")
    check("app pages load from any address", "no-cache" in (deep.get("Cache-Control") or ""))

    email = f"smoke-{secrets.token_hex(5)}@example.com"
    password = secrets.token_urlsafe(16)
    client.request(
        "POST", "/api/v1/auth/register", {"email": email, "password": password}, expect=(201,)
    )
    _, tokens, _ = client.request(
        "POST", "/api/v1/auth/login", {"email": email, "password": password}
    )
    client.token = tokens["access_token"]
    _, me, _ = client.request("GET", "/api/v1/auth/me")
    check("register, log in, me", me["email"] == email)

    _, document, _ = client.request(
        "POST", "/api/v1/documents/upload", files=("guide.md", GUIDE.encode()), expect=(201, 202)
    )
    deadline = time.monotonic() + 120
    status = {}
    while time.monotonic() < deadline:
        _, status, _ = client.request("GET", f"/api/v1/documents/{document['id']}/status")
        if status["status"] in ("ready", "failed"):
            break
        time.sleep(1)
    check(
        "upload processed by the worker", status.get("status") == "ready", json.dumps(status)[:300]
    )

    question = "Who must approve business class tickets?"
    for path, body in (
        ("/api/v1/search", {"query": question, "retriever": "dense"}),
        ("/api/v1/search", {"query": question, "retriever": "sparse"}),
        ("/api/v1/search/hybrid", {"query": question}),
        ("/api/v1/search/retrieve", {"query": question}),
    ):
        _, found, _ = client.request("POST", path, body)
        check(
            f"search {path.rsplit('/', 1)[-1]} {body.get('retriever', '')}".strip(),
            bool(found["results"]) and found["results"][0]["document_id"] == document["id"],
        )

    code, answer, _ = client.request(
        "POST", "/api/v1/chat", {"question": question}, expect=(200, 503)
    )
    if code == 200:
        check("answer", answer["status"] in ("answered", "abstained"))
    else:
        check("answer unavailable without an API key (clean 503)", answer["error"]["code"] != "")

    client.request("DELETE", f"/api/v1/documents/{document['id']}", expect=(204,))
    client.request(
        "POST", "/api/v1/auth/logout", {"refresh_token": tokens["refresh_token"]}, expect=(204,)
    )
    client.request(
        "POST", "/api/v1/auth/refresh", {"refresh_token": tokens["refresh_token"]}, expect=(401,)
    )
    check("delete and log out", True)
    print("smoke test passed")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    try:
        sys.exit(main(sys.argv[1]))
    except (AssertionError, urllib.error.URLError, KeyError) as error:
        print(f"FAILED {error}")
        sys.exit(1)
