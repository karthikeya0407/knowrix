"""Per-user limits (Phase 16): the storage quota and the daily spending limit for answers."""

import asyncio
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.main import create_app

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"


def _client(settings: Settings, tmp_path: Path, **changes) -> TestClient:
    application = create_app(
        settings.model_copy(update=changes), storage=LocalFileStorage(tmp_path / "uploads")
    )
    return TestClient(application, backend_options={"loop_factory": asyncio.SelectorEventLoop})


def _login(client: TestClient) -> dict[str, str]:
    email = f"limit-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict, name: str, size: int):
    text = (b"Quota filler zebra quartz xylophone. " * 10)[:size]
    return client.post(f"{API}/documents/upload", headers=headers, files={"file": (name, text)})


def test_uploads_stop_at_the_storage_quota(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(test_settings, tmp_path, storage_quota_bytes=200) as client:
        alice = _login(client)
        first = _upload(client, alice, "one.txt", 120)
        assert first.status_code == 201
        full = _upload(client, alice, "two.txt", 120)
        assert full.status_code == 422
        assert full.json()["error"]["code"] == "quota_exceeded"
        version = client.post(
            f"{API}/documents/{first.json()['id']}/versions",
            headers=alice,
            files={"file": ("one.txt", b"A newer version. " * 6)},
        )
        assert version.status_code == 422  # every version counts
        bob = _login(client)
        bobs = _upload(client, bob, "two.txt", 120)
        assert bobs.status_code == 201  # per user
        client.delete(f"{API}/documents/{first.json()['id']}", headers=alice)
        again = _upload(client, alice, "two.txt", 120)
        assert again.status_code == 201  # space freed
        # Leave nothing behind for other tests' searches over every document.
        client.delete(f"{API}/documents/{again.json()['id']}", headers=alice)
        client.delete(f"{API}/documents/{bobs.json()['id']}", headers=bob)


def test_answers_stop_at_the_daily_spending_limit(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    # The stand-in model, priced so one answer costs more than the limit.
    prices = {"fake-llm-v1": {"input": 1000.0, "output": 1000.0}}
    with _client(
        test_settings, tmp_path, llm_prices=prices, chat_daily_spend_limit_usd=0.01
    ) as client:
        headers = _login(client)
        mine = _upload(client, headers, "rules.txt", 200)
        assert mine.status_code == 201
        question = {"question": "What does the zebra quartz xylophone filler say?"}
        first = client.post(f"{API}/chat", headers=headers, json=question)
        assert first.status_code == 200 and first.json()["cost_usd"] > 0.01
        refused = client.post(f"{API}/chat", headers=headers, json=question)
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "spending_limit"
        assert 1 <= int(refused.headers["Retry-After"]) <= 86401
        other = _login(client)
        theirs = _upload(client, other, "rules.txt", 200)
        assert client.post(f"{API}/chat", headers=other, json=question).status_code == 200
        client.delete(f"{API}/documents/{mine.json()['id']}", headers=headers)
        client.delete(f"{API}/documents/{theirs.json()['id']}", headers=other)
