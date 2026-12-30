"""The loophole fixes (2026-12-30) against the real database: an answer the reader leaves still
counts against the daily limit, limits for the whole server (accounts, spending, storage),
wrong passwords pause one account, and the owner can turn an account off."""

import asyncio
import uuid
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.generation.providers import FakeLLMProvider, LLMUnavailableError, TextDelta
from app.main import create_app
from app.models import AuditEvent, RefreshToken, Role, User

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"
TEXT = b"The zebra quartz xylophone rule: every visitor signs the green book at the door. " * 3
QUESTION = {"question": "What does the zebra quartz xylophone rule say?"}
# The stand-in model, priced so that even part of an answer costs more than a cent.
PRICES = {"fake-llm-v1": {"input": 1000.0, "output": 1000.0}}


class SlowProvider(FakeLLMProvider):
    """The stand-in, writing one word at a time like a real model."""

    async def stream(self, request):
        async for event in super().stream(request):
            if isinstance(event, TextDelta):
                await asyncio.sleep(0.05)
            yield event


class FailsPartWayProvider(FakeLLMProvider):
    """Writes a few words, then the connection breaks."""

    async def stream(self, request):
        yield TextDelta("According to ")
        yield TextDelta("your documents, ")
        raise LLMUnavailableError("APIConnectionError")


class LeaveAfterFirstWords:
    """Wraps the app: once the first `delta` event is sent, the client 'closes the tab'
    (the server is told the client disconnected), as a browser's Stop button would."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["path"] != f"{API}/chat":
            await self.app(scope, receive, send)
            return
        first_words = anyio.Event()
        request_read = False

        async def watched_send(message) -> None:
            await send(message)
            if message["type"] == "http.response.body" and b"event: delta" in message.get(
                "body", b""
            ):
                first_words.set()

        async def leaving_receive():
            nonlocal request_read
            if not request_read:
                message = await receive()
                if message["type"] == "http.request" and not message.get("more_body", False):
                    request_read = True
                return message
            await first_words.wait()
            return {"type": "http.disconnect"}

        await self.app(scope, leaving_receive, watched_send)


def _app(settings: Settings, tmp_path: Path, provider: Any = None, **changes: Any):
    return create_app(
        settings.model_copy(update=changes),
        storage=LocalFileStorage(tmp_path / "uploads"),
        llm_provider=provider,
    )


def _client(app: Any) -> TestClient:
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


def _register(client: TestClient) -> tuple[str, Any]:
    email = f"limits-{uuid.uuid4().hex[:12]}@example.com"
    response = client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    return email, response


def _login(client: TestClient) -> dict[str, str]:
    email, _ = _register(client)
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict):
    return client.post(
        f"{API}/documents/upload", headers=headers, files={"file": ("rules.txt", TEXT)}
    )


def _answers(client: TestClient, headers: dict) -> list[dict]:
    conversations = client.get(f"{API}/chat/conversations", headers=headers).json()["items"]
    found = []
    for conversation in conversations:
        messages = client.get(
            f"{API}/chat/conversations/{conversation['id']}/messages", headers=headers
        ).json()["items"]
        found += [m for m in messages if m["role"] == "assistant"]
    return found


def test_an_answer_the_reader_leaves_still_counts_against_the_daily_limit(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    app = _app(
        test_settings,
        tmp_path,
        SlowProvider(),
        llm_prices=PRICES,
        chat_daily_spend_limit_usd=0.01,
        cache_answers_enabled=False,
    )
    with _client(LeaveAfterFirstWords(app)) as client:
        headers = _login(client)
        document = _upload(client, headers)
        assert document.status_code == 201
        with client.stream(
            "POST", f"{API}/chat", headers=headers, json={**QUESTION, "stream": True}
        ) as response:
            raw = "".join(response.iter_text())
        assert "event: delta" in raw and "event: done" not in raw  # left before the end
        [unfinished] = _answers(client, headers)
        assert unfinished["status"] == "unverified" and unfinished["cost_usd"] > 0.01
        refused = client.post(f"{API}/chat", headers=headers, json=QUESTION)
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "spending_limit"
        client.delete(f"{API}/documents/{document.json()['id']}", headers=headers)


def test_an_answer_that_breaks_part_way_is_charged(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    app = _app(test_settings, tmp_path, FailsPartWayProvider(), llm_prices=PRICES)
    with _client(app) as client:
        headers = _login(client)
        document = _upload(client, headers)
        with client.stream(
            "POST", f"{API}/chat", headers=headers, json={**QUESTION, "stream": True}
        ) as response:
            raw = "".join(response.iter_text())
        assert "event: error" in raw
        [unfinished] = _answers(client, headers)
        assert unfinished["content"] == "According to your documents, "
        assert unfinished["cost_usd"] > 0
        client.delete(f"{API}/documents/{document.json()['id']}", headers=headers)


def test_new_accounts_stop_at_the_server_limit(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(_app(test_settings, tmp_path)) as client:
        _, first = _register(client)  # at least one account exists
        assert first.status_code == 201
    with _client(_app(test_settings, tmp_path, registration_max_users=1)) as client:
        _, refused = _register(client)
        assert refused.status_code == 403
        assert "not taking new accounts" in refused.json()["error"]["message"]


def test_answers_stop_at_the_server_daily_limit(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(_app(test_settings, tmp_path, llm_prices=PRICES)) as client:
        alice = _login(client)
        hers = _upload(client, alice)
        paid = client.post(f"{API}/chat", headers=alice, json=QUESTION)
        assert paid.status_code == 200 and paid.json()["cost_usd"] > 0.01
    limited = _app(
        test_settings,
        tmp_path,
        llm_prices=PRICES,
        chat_daily_spend_limit_usd=0,  # no per-account limit: only the server's
        chat_total_daily_spend_limit_usd=0.01,
    )
    with _client(limited) as client:
        bob = _login(client)  # a fresh account gets no fresh budget
        his = _upload(client, bob)
        refused = client.post(f"{API}/chat", headers=bob, json=QUESTION)
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "spending_limit"
        assert "This Knowrix" in refused.json()["error"]["message"]
        client.delete(f"{API}/documents/{his.json()['id']}", headers=bob)
        client.delete(f"{API}/documents/{hers.json()['id']}", headers=alice)


def test_uploads_stop_at_the_server_storage_total(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(_app(test_settings, tmp_path, storage_total_quota_bytes=1)) as client:
        headers = _login(client)
        full = _upload(client, headers)
        assert full.status_code == 422
        assert full.json()["error"]["code"] == "quota_exceeded"
        assert "storage is full" in full.json()["error"]["message"]


def test_wrong_passwords_pause_that_account_from_any_address(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    rules = {"auth": "100/minute", "login_failures": "3/hour"}
    app = _app(test_settings, tmp_path, rate_limit_enabled=True, rate_limits=rules)
    with _client(app) as client:
        email, _ = _register(client)
        wrong = {"email": email.upper(), "password": "not the password at all"}
        for _ in range(3):
            assert client.post(f"{API}/auth/login", json=wrong).status_code == 401
        right = {"email": email, "password": PASSWORD}
        paused = client.post(f"{API}/auth/login", json=right)
        assert paused.status_code == 429  # the right password waits too: no more guessing
        assert int(paused.headers["Retry-After"]) >= 1
        other, _ = _register(client)
        assert (
            client.post(
                f"{API}/auth/login", json={"email": other, "password": PASSWORD}
            ).status_code
            == 200
        )


@pytest.mark.anyio
async def test_the_management_command_turns_an_account_off_and_on(session) -> None:
    from datetime import UTC, datetime, timedelta

    from app.admin import RoleChangeError, set_active

    role = await session.scalar(select(Role).where(Role.name == "user"))
    user = User(email=f"off-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", role_id=role.id)
    session.add(user)
    await session.flush()
    for _ in range(2):  # signed in on two devices
        session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=uuid.uuid4().hex,
                family_id=uuid.uuid4(),
                expires_at=datetime.now(UTC) + timedelta(days=7),
            )
        )
    await session.commit()

    assert await set_active(session, user.email.upper(), False) == ("enabled", "disabled")
    assert await set_active(session, user.email, False) == ("disabled", "disabled")
    await session.refresh(user)
    assert user.is_active is False
    tokens = list(
        await session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id))
    )
    assert all(token.revoked_at is not None for token in tokens)  # signed out everywhere
    assert await set_active(session, user.email, True) == ("disabled", "enabled")
    actions = list(
        await session.scalars(
            select(AuditEvent.action)
            .where(AuditEvent.target_id == user.id)
            .order_by(AuditEvent.created_at)
        )
    )
    assert actions == ["user.disabled", "user.enabled"]
    with pytest.raises(RoleChangeError, match="No account"):
        await set_active(session, "nobody@example.com", False)
