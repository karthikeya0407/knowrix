"""The remaining loophole fixes (2026-12-30) against the real database: changing the password
and signing out everywhere end every session at once (KI-108), one user's answers are limited
to a few at a time (KI-107), and answers come only from the asker's own documents, also for
administrators (KI-109)."""

import asyncio
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.main import create_app
from app.models import Role, User

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "a brand new passphrase here"
API = "/api/v1"
TEXT = b"The heron lantern rule: every visitor rings the copper bell twice at the gate. " * 3
QUESTION = {"question": "What does the heron lantern rule say about the copper bell?"}


def _client(settings: Settings, tmp_path: Path, **changes: Any) -> TestClient:
    application = create_app(
        settings.model_copy(update=changes), storage=LocalFileStorage(tmp_path / "uploads")
    )

    async def promote(email: str, session: SessionDep) -> None:
        role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=role))
        await session.commit()

    application.add_api_route("/test/promote/{email}", promote, methods=["POST"])
    return TestClient(application, backend_options={"loop_factory": asyncio.SelectorEventLoop})


def _register(client: TestClient, admin: bool = False) -> str:
    email = f"account-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    if admin:
        client.post(f"/test/promote/{email}")
    return email


def _login(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    response = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    return response.json() if response.status_code == 200 else {"status": response.status_code}


def _bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _refresh(client: TestClient, tokens: dict) -> int:
    body = {"refresh_token": tokens["refresh_token"]}
    return client.post(f"{API}/auth/refresh", json=body).status_code


def test_changing_the_password_ends_every_other_session_at_once(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(test_settings, tmp_path) as client:
        email = _register(client)
        laptop, phone = _login(client, email), _login(client, email)
        time.sleep(1.1)  # tokens say when they were issued to the second
        wrong = client.post(
            f"{API}/auth/password",
            headers=_bearer(laptop),
            json={"current_password": "not the password", "new_password": NEW_PASSWORD},
        )
        assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "wrong_password"
        same = client.post(
            f"{API}/auth/password",
            headers=_bearer(laptop),
            json={"current_password": PASSWORD, "new_password": PASSWORD},
        )
        assert same.status_code == 422
        changed = client.post(
            f"{API}/auth/password",
            headers=_bearer(laptop),
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert changed.status_code == 200
        fresh = changed.json()

        # Every earlier session is over: access tokens at once, refresh tokens too.
        for old in (laptop, phone):
            assert client.get(f"{API}/auth/me", headers=_bearer(old)).status_code == 401
            assert _refresh(client, old) == 401
        # The device that changed it carries on with its new session.
        assert client.get(f"{API}/auth/me", headers=_bearer(fresh)).status_code == 200
        assert _refresh(client, fresh) == 200
        assert _login(client, email) == {"status": 401}
        assert "access_token" in _login(client, email, NEW_PASSWORD)


def test_a_wrong_current_password_counts_towards_the_account_pause(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    rules = {"auth": "100/minute", "login_failures": "2/hour"}
    with _client(test_settings, tmp_path, rate_limit_enabled=True, rate_limits=rules) as client:
        email = _register(client)
        headers = _bearer(_login(client, email))
        guess = {"current_password": "a guess", "new_password": NEW_PASSWORD}
        for _ in range(2):
            assert (
                client.post(f"{API}/auth/password", headers=headers, json=guess).status_code == 422
            )
        right = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
        assert client.post(f"{API}/auth/password", headers=headers, json=right).status_code == 429


def test_signing_out_everywhere_ends_every_session(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(test_settings, tmp_path) as client:
        email = _register(client)
        laptop, phone = _login(client, email), _login(client, email)
        time.sleep(1.1)
        response = client.post(f"{API}/auth/logout-everywhere", headers=_bearer(phone))
        assert response.status_code == 204
        for old in (laptop, phone):
            assert client.get(f"{API}/auth/me", headers=_bearer(old)).status_code == 401
            assert _refresh(client, old) == 401
        again = _login(client, email)  # signing in again works
        assert client.get(f"{API}/auth/me", headers=_bearer(again)).status_code == 200


def test_only_so_many_answers_per_user_are_written_at_once(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(test_settings, tmp_path, chat_max_concurrent_per_user=1) as client:
        email = _register(client)
        headers = _bearer(_login(client, email))
        document = client.post(
            f"{API}/documents/upload", headers=headers, files={"file": ("rules.txt", TEXT)}
        )
        user_id = client.get(f"{API}/auth/me", headers=headers).json()["id"]
        slots = client.app.state.answer_slots

        # Answers one after another each take the slot and give it back.
        assert client.post(f"{API}/chat", headers=headers, json=QUESTION).status_code == 200
        with client.stream(
            "POST", f"{API}/chat", headers=headers, json={**QUESTION, "stream": True}
        ) as response:
            assert "event: done" in "".join(response.iter_text())
        assert client.post(f"{API}/chat", headers=headers, json=QUESTION).status_code == 200

        # While another answer is being written, the next one is refused before it starts.
        assert client.portal.call(slots.acquire, user_id)
        busy = client.post(f"{API}/chat", headers=headers, json=QUESTION)
        assert busy.status_code == 429
        assert busy.json()["error"]["code"] == "answers_in_progress"
        assert busy.headers["Retry-After"] == "5"
        client.portal.call(slots.release, user_id)
        assert client.post(f"{API}/chat", headers=headers, json=QUESTION).status_code == 200
        client.delete(f"{API}/documents/{document.json()['id']}", headers=headers)


def test_administrators_get_answers_only_from_their_own_documents(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(test_settings, tmp_path) as client:
        bob = _bearer(_login(client, _register(client)))
        his = client.post(
            f"{API}/documents/upload", headers=bob, files={"file": ("rules.txt", TEXT)}
        ).json()["id"]
        admin = _bearer(_login(client, _register(client, admin=True)))
        # Administrators still see every document in the document list...
        listed = client.get(f"{API}/documents", headers=admin, params={"limit": 100}).json()
        assert listed["total"] >= 1
        # ...but an answer never reads another user's document (it could carry instructions
        # aimed at the model).
        answer = client.post(f"{API}/chat", headers=admin, json=QUESTION).json()
        assert all(source["document_id"] != his for source in answer["sources"])
        assert answer["citations"] == []
        assert "copper bell" not in answer["answer"]
        # Bob's own question does use it.
        own = client.post(f"{API}/chat", headers=bob, json=QUESTION).json()
        assert any(source["document_id"] == his for source in own["sources"])
        client.delete(f"{API}/documents/{his}", headers=bob)
