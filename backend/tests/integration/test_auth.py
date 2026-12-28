"""The authentication endpoints, end to end, against the real PostgreSQL."""

import asyncio
import uuid
from collections.abc import Iterator
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, update

from app.api.dependencies import require_role
from app.core.config import Settings
from app.db.session import SessionDep
from app.main import create_app
from app.models import AuditEvent, Role, User

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"


@pytest.fixture
def app(migrated_database: None, test_settings: Settings) -> FastAPI:
    application = create_app(test_settings)

    # Test-only routes: one guarded by a role, one to change a user's role or status.
    async def admin_only(
        user: Annotated[User, Depends(require_role("administrator"))],
    ) -> dict[str, str]:
        return {"email": user.email}

    async def set_user(
        email: str, session: SessionDep, role: str = "", active: bool = True
    ) -> None:
        values: dict[str, object] = {"is_active": active}
        if role:
            values["role_id"] = select(Role.id).where(Role.name == role).scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(**values))
        await session.commit()

    async def audit_actions(session: SessionDep) -> list[str]:
        rows = await session.scalars(select(AuditEvent.action).order_by(AuditEvent.created_at))
        return list(rows)

    application.add_api_route("/test/admin-only", admin_only)
    application.add_api_route("/test/users/{email}", set_user, methods=["POST"])
    application.add_api_route("/test/audit", audit_actions)
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(
        app, backend_options={"loop_factory": asyncio.SelectorEventLoop}
    ) as test_client:
        yield test_client


def _email() -> str:
    """A fresh email per test: these tests commit, so they must not collide."""
    return f"user-{uuid.uuid4().hex[:12]}@example.com"


def _register(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password})


def _login(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_creates_a_user_without_exposing_the_password(client: TestClient) -> None:
    email = _email()

    response = _register(client, email.upper())

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == email  # stored in lowercase
    assert body["role"] == "user"
    assert body["is_active"] is True
    assert "password" not in response.text
    assert "hash" not in response.text


def test_register_twice_with_the_same_email_is_a_conflict(client: TestClient) -> None:
    email = _email()
    _register(client, email)

    response = _register(client, email)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


@pytest.mark.parametrize(
    ("email", "password"),
    [("not-an-email", PASSWORD), ("valid@example.com", "Tiny-pass1")],
)
def test_register_rejects_invalid_input(client: TestClient, email: str, password: str) -> None:
    response = _register(client, email, password)

    assert response.status_code == 422
    assert password not in response.text


def test_login_returns_tokens_that_identify_the_user(client: TestClient) -> None:
    email = _email()
    _register(client, email)

    response = _login(client, email.upper())

    assert response.status_code == 200
    tokens = response.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 15 * 60
    me = client.get("/api/v1/auth/me", headers=_bearer(tokens["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == email


def test_wrong_password_and_unknown_email_get_the_same_answer(client: TestClient) -> None:
    email = _email()
    _register(client, email)

    wrong_password = _login(client, email, "wrong password here")
    unknown_email = _login(client, _email())

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"


def test_disabled_account_cannot_log_in(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    client.post(f"/test/users/{email}", params={"active": False})

    assert _login(client, email).status_code == 401


def test_me_requires_a_valid_token(client: TestClient) -> None:
    no_token = client.get("/api/v1/auth/me")
    bad_token = client.get("/api/v1/auth/me", headers=_bearer("not.a.token"))

    assert no_token.status_code == bad_token.status_code == 401
    assert no_token.headers["WWW-Authenticate"] == "Bearer"


def test_disabled_account_is_refused_even_with_a_valid_token(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    access_token = _login(client, email).json()["access_token"]
    client.post(f"/test/users/{email}", params={"active": False})

    assert client.get("/api/v1/auth/me", headers=_bearer(access_token)).status_code == 401


def test_refresh_rotates_the_refresh_token(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    first = _login(client, email).json()

    second = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})

    assert second.status_code == 200
    new_tokens = second.json()
    assert new_tokens["refresh_token"] != first["refresh_token"]
    me = client.get("/api/v1/auth/me", headers=_bearer(new_tokens["access_token"]))
    assert me.status_code == 200


def test_reusing_an_old_refresh_token_ends_the_session(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    first = _login(client, email).json()
    second = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})

    # The old token is presented again, as an attacker who stole it would do.
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    after = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second.json()["refresh_token"]}
    )

    assert reuse.status_code == 401
    assert after.status_code == 401  # the legitimate newer token was revoked too


def test_logout_revokes_the_refresh_token(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    tokens = _login(client, email).json()

    logout = client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert logout.status_code == 204
    assert refresh.status_code == 401


def test_logout_with_an_unknown_token_still_succeeds(client: TestClient) -> None:
    response = client.post("/api/v1/auth/logout", json={"refresh_token": "unknown"})

    assert response.status_code == 204


def test_role_guard_allows_administrators_only(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    user_token = _login(client, email).json()["access_token"]

    as_user = client.get("/test/admin-only", headers=_bearer(user_token))
    client.post(f"/test/users/{email}", params={"role": "administrator"})
    as_admin = client.get("/test/admin-only", headers=_bearer(user_token))

    assert as_user.status_code == 403
    assert as_user.json()["error"]["code"] == "permission_denied"
    assert as_admin.status_code == 200  # the role is read from the database on every request


def test_logins_are_recorded_in_the_audit_log(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    _login(client, email, "wrong password here")
    _login(client, email)

    actions = client.get("/test/audit").json()

    assert "auth.registered" in actions
    assert "auth.login_failed" in actions
    assert "auth.login_succeeded" in actions


def test_a_cookie_session_never_shows_the_refresh_token_to_page_scripts(
    client: TestClient,
) -> None:
    """Frontend Phase 1: browsers keep the refresh token in an HttpOnly cookie only."""
    email = _email()
    _register(client, email)
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD, "session": "cookie"}
    )
    assert response.status_code == 200
    assert response.json()["refresh_token"] is None
    cookie = response.headers["set-cookie"]
    for attribute in ("knowrix_refresh=", "HttpOnly", "SameSite=strict", "Path=/api/v1/auth"):
        assert attribute in cookie
    assert "Secure" not in cookie  # only in production (HTTPS)
    first = client.cookies.get("knowrix_refresh")

    refreshed = client.post("/api/v1/auth/refresh")  # no body: the cookie is used
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] is None
    assert (
        client.get("/api/v1/auth/me", headers=_bearer(refreshed.json()["access_token"])).status_code
        == 200
    )
    rotated = client.cookies.get("knowrix_refresh")
    assert rotated and rotated != first

    # The old cookie value was rotated away: replaying it is refused.
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": first}).status_code == 401

    # The replay revoked the whole session (Phase 3 reuse detection), so start a new one.
    client.cookies.clear()
    client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD, "session": "cookie"}
    )
    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert (
        'knowrix_refresh=""' in logout.headers["set-cookie"]
        or "Max-Age=0" in logout.headers["set-cookie"]
    )
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_without_any_token_is_refused(client: TestClient) -> None:
    client.cookies.clear()
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_the_body_session_still_works_unchanged(client: TestClient) -> None:
    email = _email()
    _register(client, email)
    tokens = _login(client, email).json()
    assert tokens["refresh_token"]
    assert (
        "set-cookie"
        not in client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).headers
    )


def test_the_refresh_cookie_is_secure_in_production(test_settings: Settings) -> None:
    from starlette.responses import Response

    from app.api.v1.endpoints.auth import _set_refresh_cookie

    response = Response()
    _set_refresh_cookie(
        response, test_settings.model_copy(update={"environment": "production"}), "t"
    )
    assert "Secure" in response.headers["set-cookie"]


def test_an_invite_code_makes_sign_up_invite_only(
    migrated_database: None, test_settings: Settings
) -> None:
    settings = test_settings.model_copy(
        update={"registration_invite_code": SecretStr("open sesame 42")}
    )
    body = {"email": _email(), "password": "correct horse battery staple"}
    with TestClient(
        create_app(settings), backend_options={"loop_factory": asyncio.SelectorEventLoop}
    ) as client:
        missing = client.post("/api/v1/auth/register", json=body)
        wrong = client.post("/api/v1/auth/register", json={**body, "invite_code": "guess"})
        right = client.post("/api/v1/auth/register", json={**body, "invite_code": "open sesame 42"})
    assert missing.status_code == wrong.status_code == 403
    assert "invite code" in missing.json()["error"]["message"]
    assert right.status_code == 201
