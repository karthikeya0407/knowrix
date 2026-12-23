"""Phase 16 end to end (TD-087, TD-088): cached searches and answers, invalidation when
documents change, no sharing between users, rate limits, and the statistics endpoint.
Memory cache and stand-in models."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.generation.providers import FakeLLMProvider
from app.main import create_app
from app.models import Role, User

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"
HOLIDAYS = "# Vacation\n\nStaff receive 25 vacation days annually, booked in the planner.\n"
EXPENSES = "# Mileage\n\nStaff vacation mileage is reimbursed within ten working days.\n"
QUESTION = "How many vacation days do staff receive annually?"


class CountingProvider(FakeLLMProvider):
    def __init__(self) -> None:
        self.calls = 0

    async def stream(self, request):
        self.calls += 1
        async for event in super().stream(request):
            yield event


def _client(settings: Settings, tmp_path: Path, provider=None, **changes: Any) -> TestClient:
    settings = settings.model_copy(
        update={
            "cache_backend": "memory",
            "chunk_size_tokens": 40,
            "chunk_overlap_tokens": 8,
            **changes,
        }
    )
    application = create_app(
        settings, storage=LocalFileStorage(tmp_path / "uploads"), llm_provider=provider
    )

    async def promote(email: str, session: SessionDep) -> None:
        role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=role))
        await session.commit()

    application.add_api_route("/test/promote/{email}", promote, methods=["POST"])
    return TestClient(application, backend_options={"loop_factory": asyncio.SelectorEventLoop})


def _login(client: TestClient, admin: bool = False) -> dict[str, str]:
    email = f"cache-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    if admin:
        client.post(f"/test/promote/{email}")
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict, name: str, text: str) -> str:
    response = client.post(
        f"{API}/documents/upload", headers=headers, files={"file": (name, text.encode())}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _retrieve(client: TestClient, headers: dict, query: str = QUESTION) -> dict:
    response = client.post(
        f"{API}/search/retrieve", headers=headers, json={"query": query, "top_k": 5}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> Iterator[TestClient]:
    with _client(test_settings, tmp_path) as test:
        yield test


def test_a_repeated_search_is_served_from_the_cache(client: TestClient) -> None:
    headers = _login(client)
    _upload(client, headers, "holidays.md", HOLIDAYS)

    first = _retrieve(client, headers)
    second = _retrieve(client, headers)

    assert (first["cached"], second["cached"]) == (False, True)
    assert second["results"] == first["results"]
    assert set(second["timings_ms"]) == {"cache", "total"}
    for path, body in (
        ("/search", {"query": QUESTION, "retriever": "sparse"}),
        ("/search", {"query": QUESTION, "retriever": "dense"}),
        ("/search/hybrid", {"query": QUESTION}),
    ):
        responses = [
            client.post(f"{API}{path}", headers=headers, json=body).json() for _ in range(2)
        ]
        assert [r["cached"] for r in responses] == [False, True], path
        assert responses[0]["results"] == responses[1]["results"]
    # Other settings in the request: another entry.
    other = client.post(
        f"{API}/search/retrieve", headers=headers, json={"query": QUESTION, "top_k": 3}
    ).json()
    assert other["cached"] is False


def test_a_document_change_makes_cached_results_stale(client: TestClient) -> None:
    headers = _login(client)
    holidays = _upload(client, headers, "holidays.md", HOLIDAYS)
    assert _retrieve(client, headers)["cached"] is False

    _upload(client, headers, "expenses.md", EXPENSES)
    after_upload = _retrieve(client, headers)
    assert after_upload["cached"] is False
    assert {r["filename"] for r in after_upload["results"]} == {"holidays.md", "expenses.md"}

    assert client.delete(f"{API}/documents/{holidays}", headers=headers).status_code == 204
    after_delete = _retrieve(client, headers)
    assert after_delete["cached"] is False
    assert {r["filename"] for r in after_delete["results"]} == {"expenses.md"}

    response = client.post(
        f"{API}/documents/{holidays}/versions", headers=headers, files={"file": ("x.md", b"x")}
    )
    assert response.status_code == 404  # deleted; nothing more to check here


def test_users_never_share_cached_results(client: TestClient) -> None:
    alice = _login(client)
    bob = _login(client)
    _upload(client, alice, "holidays.md", HOLIDAYS)
    assert _retrieve(client, alice)["results"]

    bobs = _retrieve(client, bob)
    assert bobs["cached"] is False and bobs["results"] == []


def test_a_repeated_question_is_answered_from_the_cache_at_no_cost(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    provider = CountingProvider()
    with _client(test_settings, tmp_path, provider) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        first = client.post(f"{API}/chat", headers=headers, json={"question": QUESTION}).json()
        second = client.post(f"{API}/chat", headers=headers, json={"question": QUESTION}).json()
        streamed = client.post(
            f"{API}/chat", headers=headers, json={"question": QUESTION, "stream": True}
        )

    assert provider.calls == 1
    assert (first["answer_cached"], second["answer_cached"]) == (False, True)
    assert second["answer"] == first["answer"] and second["citations"] == first["citations"]
    assert second["status"] == "answered"
    assert second["usage"]["input_tokens"] == 0 and second["cost_usd"] == 0
    assert '"answer_cached": true' in streamed.text and "event: citation" in streamed.text


def test_answers_are_not_cached_when_switched_off(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    provider = CountingProvider()
    with _client(test_settings, tmp_path, provider, cache_answers_enabled=False) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        for _ in range(2):
            client.post(f"{API}/chat", headers=headers, json={"question": QUESTION})
    assert provider.calls == 2


def test_rate_limits_refuse_with_429_and_retry_after(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    rules = {"auth": "3/minute", "search": "2/minute"}
    with _client(test_settings, tmp_path, rate_limit_enabled=True, rate_limits=rules) as client:
        headers = _login(client)  # register + login: 2 of 3
        bad = {"email": "nobody@example.com", "password": "wrong password here"}
        assert client.post(f"{API}/auth/login", json=bad).status_code == 401  # the third
        refused = client.post(f"{API}/auth/login", json=bad)
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "rate_limited"
        assert int(refused.headers["Retry-After"]) >= 1

        for _ in range(2):
            assert (
                client.post(f"{API}/search", headers=headers, json={"query": "x"}).status_code
                == 200
            )
        assert client.post(f"{API}/search", headers=headers, json={"query": "x"}).status_code == 429
        # Groups without a rule are not limited.
        assert client.get(f"{API}/documents", headers=headers).status_code == 200


def test_refreshing_a_session_has_its_own_limit_apart_from_logins(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    """Frontend Phase 6: the browser refreshes on every page load, so reloading must not use up
    the login attempts (or lock out the session after a few reloads)."""
    rules = {"auth": "2/minute", "session": "4/minute"}
    with _client(test_settings, tmp_path, rate_limit_enabled=True, rate_limits=rules) as client:
        for _ in range(4):  # no cookie: refused as unauthenticated, but counted as sessions
            assert client.post(f"{API}/auth/refresh").status_code == 401
        assert client.post(f"{API}/auth/refresh").status_code == 429
        # The login attempts are untouched by all those refreshes.
        bad = {"email": "nobody@example.com", "password": "wrong password here"}
        assert client.post(f"{API}/auth/login", json=bad).status_code == 401
        assert client.post(f"{API}/auth/login", json=bad).status_code == 401
        assert client.post(f"{API}/auth/login", json=bad).status_code == 429


def test_the_statistics_endpoint_counts_hits_for_administrators(client: TestClient) -> None:
    admin = _login(client, admin=True)
    user = _login(client)
    assert client.get(f"{API}/system/stats", headers=user).status_code == 403
    _upload(client, admin, "holidays.md", HOLIDAYS)
    for _ in range(2):
        _retrieve(client, admin)
    stats = client.get(f"{API}/system/stats", headers=admin).json()
    assert stats["cache"]["backend"] == "memory"
    assert stats["cache"]["kinds"]["retrieval"]["hits"] >= 1
    assert stats["database_pool"]["size"] >= 1
    assert stats["rate_limits"]["enabled"] is False
