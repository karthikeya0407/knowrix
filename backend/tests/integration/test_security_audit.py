"""Phase 18 security audit (end to end): forged and expired tokens on every protected route,
administrator routes, another user's documents on every document route, SQL injection
payloads, malformed requests on every route, malicious uploads, rate-limit bypass attempts and
security headers. Real database; stand-in models."""

import asyncio
import io
import json
import uuid
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.main import create_app
from app.models import Role, User

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"
PUBLIC = {
    f"{API}/health",
    f"{API}/health/ready",
    f"{API}/auth/register",
    f"{API}/auth/login",
    f"{API}/auth/refresh",
    f"{API}/auth/logout",
}
ADMIN_PREFIXES = (f"{API}/evaluation", f"{API}/jobs", f"{API}/system")
# Routes that take no body and end the caller's own sessions: sending them malformed bodies
# would only sign the test's account out (they are still checked for tokens).
ENDS_SESSIONS = {f"{API}/auth/logout-everywhere"}
INJECTIONS = [
    "' OR '1'='1",
    "'; DROP TABLE users; --",
    '" OR 1=1 --',
    "1; SELECT pg_sleep(5)",
    "holiday') UNION SELECT email, password_hash FROM users --",
    "a & b | !c <-> d:* (e)",
    "\\x00\\'\\\"",
    "%' AND 1=0 UNION ALL SELECT NULL--",
]


@pytest.fixture
def app(migrated_database: None, test_settings: Settings, tmp_path: Path):
    settings = test_settings.model_copy(update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8})
    application = create_app(settings, storage=LocalFileStorage(tmp_path / "uploads"))

    async def promote(email: str, session: SessionDep) -> None:
        role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=role))
        await session.commit()

    async def users(session: SessionDep) -> int:
        return await session.scalar(select(func.count(User.id))) or 0

    async def crash() -> None:
        raise RuntimeError("an unexpected bug")

    application.add_api_route("/test/promote/{email}", promote, methods=["POST"])
    application.add_api_route("/test/users", users)
    application.add_api_route("/test/crash", crash)
    return application


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(
        app,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
        raise_server_exceptions=False,
    ) as test:
        yield test


def _account(client: TestClient, admin: bool = False) -> tuple[str, dict[str, str]]:
    email = f"audit-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    if admin:
        client.post(f"/test/promote/{email}")
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).json()
    return email, {"Authorization": f"Bearer {tokens['access_token']}"}


def _routes(app) -> list[tuple[str, str]]:
    """Every protected route, from the OpenAPI schema (the app's own list of routes)."""
    found = []
    for path, operations in app.openapi()["paths"].items():
        if path.startswith(API) and path not in PUBLIC:
            for method in sorted(operations):
                found.append((method.upper(), path))
    return found


def _fill(path: str, value: str | None = None) -> str:
    """Replace every {parameter} in a path with an id."""
    out = path
    while "{" in out:
        start, end = out.index("{"), out.index("}")
        out = out[:start] + (value or str(uuid.uuid4())) + out[end + 1 :]
    return out


def _no_internals(response) -> None:
    text = response.text
    assert "Traceback" not in text and "sqlalchemy" not in text.lower()
    assert "psycopg" not in text.lower() and 'File "' not in text


def _forged_tokens(settings: Settings, user_id: str) -> dict[str, str | None]:
    key = settings.jwt_secret_key.get_secret_value()
    now = datetime.now(UTC)
    good = {"sub": user_id, "type": "access", "iat": now, "exp": now + timedelta(minutes=5)}
    return {
        "missing": None,
        "garbage": "not-a-token",
        "expired": jwt.encode({**good, "exp": now - timedelta(seconds=1)}, key, algorithm="HS256"),
        "wrong key": jwt.encode(good, "x" * 40, algorithm="HS256"),
        "alg none": jwt.encode(good, None, algorithm="none"),
        "HS512": jwt.encode(good, key, algorithm="HS512"),
        "refresh type": jwt.encode({**good, "type": "refresh"}, key, algorithm="HS256"),
        "no expiry": jwt.encode(
            {k: v for k, v in good.items() if k != "exp"}, key, algorithm="HS256"
        ),
        "unknown user": jwt.encode({**good, "sub": str(uuid.uuid4())}, key, algorithm="HS256"),
        "not a uuid": jwt.encode({**good, "sub": "admin"}, key, algorithm="HS256"),
    }


def test_every_protected_route_refuses_missing_forged_and_expired_tokens(client, app) -> None:
    email, headers = _account(client)
    user_id = client.get(f"{API}/auth/me", headers=headers).json()["id"]
    routes = _routes(app)
    assert len(routes) >= 30
    for name, token in _forged_tokens(app.state.settings, user_id).items():
        auth = {"Authorization": f"Bearer {token}"} if token else {}
        for method, path in routes:
            response = client.request(method, _fill(path), headers=auth, json={})
            assert response.status_code == 401, (name, method, path, response.status_code)
            assert response.json()["error"]["code"] == "authentication_failed"
            assert response.headers["WWW-Authenticate"] == "Bearer"


def test_a_disabled_account_is_refused_everywhere_at_once(client, app) -> None:
    email, headers = _account(client)

    async def disable() -> None:
        async with app.state.database.session_factory() as session:
            await session.execute(update(User).where(User.email == email).values(is_active=False))
            await session.commit()

    client.portal.call(disable)
    for method, path in _routes(app)[:15]:
        assert client.request(method, _fill(path), headers=headers, json={}).status_code == 401


def test_administrator_routes_refuse_ordinary_users(client, app) -> None:
    _, user = _account(client)
    admin_routes = [(m, p) for m, p in _routes(app) if p.startswith(ADMIN_PREFIXES)]
    assert len(admin_routes) >= 10
    for method, path in admin_routes:
        response = client.request(method, _fill(path), headers=user, json={})
        assert response.status_code == 403, (method, path, response.status_code)
        assert response.json()["error"]["code"] == "permission_denied"


def test_another_users_document_does_not_exist_on_any_document_route(client, app) -> None:
    _, alice = _account(client)
    _, bob = _account(client)
    upload = client.post(
        f"{API}/documents/upload",
        headers=alice,
        files={"file": ("secret.md", b"# Secret\n\nThe vault code is 4711.\n")},
    )
    document_id = upload.json()["id"]
    document_routes = [(m, p) for m, p in _routes(app) if "{document_id}" in p]
    assert len(document_routes) >= 8
    for method, path in document_routes:
        kwargs: dict[str, Any] = {"json": {}}
        if path.endswith("/versions"):
            kwargs = {"files": {"file": ("secret.md", b"# Taken over\n")}}
        response = client.request(method, _fill(path, document_id), headers=bob, **kwargs)
        assert response.status_code in (404, 422), (method, path, response.status_code)
        if response.status_code == 422:  # the request body was checked before the owner
            assert path.endswith("/preview")
        _no_internals(response)
    # Still there, unchanged, for its owner.
    assert client.get(f"{API}/documents/{document_id}", headers=alice).status_code == 200
    asked = client.post(
        f"{API}/search",
        headers=bob,
        json={"query": "vault code", "filters": {"document_ids": [document_id]}},
    )
    assert asked.json()["results"] == []
    answer = client.post(
        f"{API}/chat",
        headers=bob,
        json={"question": "What is the vault code?", "filters": {"document_ids": [document_id]}},
    ).json()
    assert "4711" not in json.dumps(answer) and answer["citations"] == []


def test_sql_injection_payloads_are_treated_as_plain_text(client) -> None:
    _, alice = _account(client)
    _, bob = _account(client)
    holiday = client.post(
        f"{API}/documents/upload",
        headers=alice,
        files={"file": ("holiday.md", b"# Holiday\n\nEveryone gets 25 days.\n")},
    )
    alices = {holiday.json()["id"]}
    users_before = client.get("/test/users").json()
    for payload in INJECTIONS:
        for path, body in (
            ("/search", {"query": payload, "retriever": "sparse"}),
            ("/search", {"query": payload, "retriever": "dense"}),
            ("/search/hybrid", {"query": payload}),
            ("/search/retrieve", {"query": payload}),
            ("/chat", {"question": payload}),
        ):
            response = client.post(f"{API}{path}", headers=bob, json=body)
            assert response.status_code in (200, 422), (payload, path, response.status_code)
            _no_internals(response)
            if path.startswith("/search") and response.status_code == 200:
                found = {r["document_id"] for r in response.json()["results"]}
                assert not found & alices  # never Alice's documents
        login = client.post(f"{API}/auth/login", json={"email": payload, "password": payload})
        assert login.status_code in (401, 422)
        titled = client.post(
            f"{API}/documents/upload",
            headers=bob,
            data={"title": payload},
            files={"file": ("t.txt", b"Plain text.")},
        )
        assert titled.status_code == 201 and titled.json()["title"] == payload  # stored literally
    assert client.get("/test/users").json() == users_before
    assert client.get(f"{API}/documents", headers=alice).json()["total"] == 1


def _bad_bodies() -> list[Any]:
    return [
        {},
        [],
        None,
        "text",
        12345,
        {"question": 1, "query": ["x"], "email": {"$ne": None}},
        {"question": "x" * 200_000, "query": "x" * 200_000},
        {"top_k": -1, "limit": "all", "filters": "everything", "settings": [1, 2]},
        {"query": "\u0000\ud800", "question": "\u202eevil"},
    ]


def test_malformed_requests_never_cause_a_server_error(client, app) -> None:
    _, admin = _account(client, admin=True)
    for method, path in _routes(app):
        if path in ENDS_SESSIONS:
            continue
        url = _fill(path)
        for body in _bad_bodies():
            raw = json.dumps(body)
            response = client.request(
                method, url, headers={**admin, "Content-Type": "application/json"}, content=raw
            )
            assert response.status_code < 500, (method, path, str(body)[:40], response.status_code)
            assert response.status_code < 300 or "error" in response.json()
            _no_internals(response)
        deep = b'{"a":' * 3000 + b"1" + b"}" * 3000  # nesting deeper than a parser should go
        for raw in (b"{not json", b"\xff\xfe\x00 invalid utf-8", b'{"a":', deep):
            response = client.request(
                method, url, headers={**admin, "Content-Type": "application/json"}, content=raw
            )
            assert response.status_code < 500, (method, path, raw, response.status_code)
    for query in ("limit=-1", "limit=abc", "offset=1e400", "limit=100000"):
        response = client.get(f"{API}/documents?{query}", headers=admin)
        assert response.status_code == 422
    assert client.get(f"{API}/documents/not-a-uuid", headers=admin).status_code == 422


def _docx_bomb(expanded_mb: int) -> bytes:
    """A small DOCX whose content expands to `expanded_mb` megabytes, written in pieces."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        with archive.open("word/document.xml", "w") as inner:
            block = b"A" * (1024 * 1024)
            for _ in range(expanded_mb):
                inner.write(block)
    return buffer.getvalue()


def test_malicious_uploads_are_refused_or_stored_harmlessly(client, app) -> None:
    _, user = _account(client)
    refused = {
        "program disguised as a PDF": ("invoice.pdf", b"MZ\x90\x00" + b"\x00" * 200),
        "script with a text extension": ("run.txt", b"\x7fELF\x02\x01\x01" + b"\x00" * 100),
        "zip archive": ("data.zip", b"PK\x03\x04" + b"\x00" * 100),
        "image": ("photo.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 100),
        "SVG with script": ("logo.svg", b"<svg onload='alert(1)'/>"),
        "double extension": ("report.pdf.exe", b"MZ\x00\x00"),
        "word file that is not a zip": ("cv.docx", b"<html>not a docx</html>"),
    }
    for name, (filename, data) in refused.items():
        response = client.post(
            f"{API}/documents/upload", headers=user, files={"file": (filename, data)}
        )
        assert response.status_code in (413, 415, 422), (name, response.status_code)
        _no_internals(response)
    # Decompression bomb: a DOCX whose text expands far beyond the limit.
    bomb = _docx_bomb(250)
    assert len(bomb) < 2 * 1024 * 1024
    response = client.post(
        f"{API}/documents/upload", headers=user, files={"file": ("bomb.docx", bomb)}
    )
    assert response.status_code == 201  # refused while it is read, before it is expanded
    status = client.get(f"{API}/documents/{response.json()['id']}/status", headers=user).json()
    assert status["status"] == "failed" and status["jobs"][0]["error_code"] == "too_large"

    # Accepted, but harmless: names cannot leave the upload folder or carry control characters,
    # and scripts in HTML are not part of the text.
    upload_dir = app.state.storage.root
    risky = client.post(
        f"{API}/documents/upload",
        headers=user,
        files={
            "file": (
                "..\\..\\..\\evil\u202egnp.html",
                b"<html><body><p>Hello</p><script>steal()</script></body></html>",
            )
        },
    )
    assert risky.status_code == 201
    stored = risky.json()
    assert "/" not in stored["original_filename"] and "\\" not in stored["original_filename"]
    assert "\u202e" not in stored["original_filename"]
    files = [p for p in upload_dir.rglob("*") if p.is_file()]
    assert files and all(upload_dir in p.resolve().parents for p in files)
    assert all("evil" not in p.name for p in files)
    content = client.get(f"{API}/documents/{stored['id']}/content", headers=user).json()
    text = " ".join(block["text"] for block in content["blocks"])
    assert "Hello" in text and "steal" not in text


def test_rate_limits_cannot_be_bypassed(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    rules = {"auth": "4/minute", "search": "3/minute"}
    settings = test_settings.model_copy(
        update={"rate_limit_enabled": True, "rate_limits": rules, "cache_backend": "memory"}
    )
    application = create_app(settings, storage=LocalFileStorage(tmp_path / "uploads"))
    with TestClient(
        application, backend_options={"loop_factory": asyncio.SelectorEventLoop}
    ) as client:
        email = f"limit-{uuid.uuid4().hex[:8]}@example.com"
        client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
        login = {"email": email, "password": PASSWORD}
        first = client.post(f"{API}/auth/login", json=login).json()
        second = client.post(f"{API}/auth/login", json={**login, "email": email.upper()}).json()
        # A made-up forwarding header does not make a new client.
        spoofed = client.post(
            f"{API}/auth/login",
            headers={"X-Forwarded-For": "203.0.113.9", "X-Real-IP": "198.51.100.7"},
            json=login,
        )
        assert spoofed.status_code == 200  # the fourth request: still allowed
        refused = client.post(
            f"{API}/auth/login", headers={"X-Forwarded-For": "192.0.2.1"}, json=login
        )
        assert refused.status_code == 429
        # Two tokens of the same user share one budget.
        tokens = [first["access_token"], second["access_token"]]
        statuses = [
            client.post(
                f"{API}/search",
                headers={"Authorization": f"Bearer {tokens[i % 2]}"},
                json={"query": f"q{i}"},
            ).status_code
            for i in range(4)
        ]
        assert statuses == [200, 200, 200, 429]
        # All three search endpoints share the group's budget.
        hybrid = client.post(
            f"{API}/search/hybrid",
            headers={"Authorization": f"Bearer {tokens[0]}"},
            json={"query": "x"},
        )
        assert hybrid.status_code == 429


def test_responses_carry_security_headers_and_500s_their_ids(client) -> None:
    for response in (
        client.get(f"{API}/health"),
        client.get(f"{API}/documents"),  # 401
        client.get("/test/crash"),  # 500
    ):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert (
            response.headers["Content-Security-Policy"]
            == "default-src 'none'; frame-ancestors 'none'"
        )
    crashed = client.get("/test/crash")
    assert crashed.status_code == 500
    assert crashed.json()["error"] == {
        "code": "internal_error",
        "message": "An unexpected error occurred.",
        "request_id": crashed.headers["X-Request-ID"],
        "details": [],
    }
    assert len(crashed.headers["X-Trace-ID"]) == 32
    _no_internals(crashed)
    docs = client.get("/docs")
    assert docs.status_code == 200 and "Content-Security-Policy" not in docs.headers
    assert docs.headers["X-Content-Type-Options"] == "nosniff"
