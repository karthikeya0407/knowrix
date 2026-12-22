"""`POST /api/v1/chat` and the conversation endpoints end to end: retrieval over the real
database, the stand-in language model (no network), answer checking and storage."""

import asyncio
import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.generation.prompts import PROMPT_VERSION
from app.generation.providers import FakeLLMProvider, LLMUnavailableError
from app.main import create_app
from app.services.chat import ANSWER_UNAVAILABLE

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
CHAT = "/api/v1/chat"

HOLIDAYS = """# Holidays

Everyone gets 25 days of paid holiday each year. Holidays must be requested two weeks in
advance, and the team lead approves holiday requests within three working days.
"""


class RecordingProvider(FakeLLMProvider):
    """The stand-in, remembering every request it was given."""

    def __init__(self) -> None:
        self.requests = []

    async def stream(self, request):
        self.requests.append(request)
        async for event in super().stream(request):
            yield event


class BrokenProvider(FakeLLMProvider):
    async def stream(self, request):
        raise LLMUnavailableError("APIConnectionError")
        yield  # pragma: no cover - makes this an async generator


def _make_app(settings: Settings, upload_dir: Path, provider: Any) -> FastAPI:
    settings = settings.model_copy(update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8})
    return create_app(settings, storage=LocalFileStorage(upload_dir), llm_provider=provider)


def _client(app: FastAPI) -> TestClient:
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def provider() -> RecordingProvider:
    return RecordingProvider()


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path, provider: RecordingProvider
) -> Iterator[TestClient]:
    with _client(_make_app(test_settings, tmp_path / "uploads", provider)) as test:
        yield test


def _login(client: TestClient) -> dict[str, str]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, content: str) -> str:
    response = client.post(
        "/api/v1/documents/upload", headers=headers, files={"file": (name, content.encode())}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _ask(client: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = client.post(CHAT, headers=headers, json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def owner(client: TestClient) -> dict[str, Any]:
    headers = _login(client)
    return {"headers": headers, "holidays": _upload(client, headers, "holidays.md", HOLIDAYS)}


def test_an_answer_cites_its_source_and_is_saved(client: TestClient, owner: dict) -> None:
    headers = owner["headers"]
    body = _ask(client, headers, question="How many days of paid holiday do I get?")

    assert body["status"] == "answered"
    assert body["prompt_version"] == PROMPT_VERSION
    assert body["model"] == "fake-llm-v1"
    assert body["cost_usd"] is None  # the stand-in has no price
    assert body["usage"]["input_tokens"] > 0
    assert set(body["timings_ms"]) == {"retrieval", "generation", "total"}
    citation = body["citations"][0]
    assert citation["rank"] == 1
    assert citation["document_id"] == owner["holidays"]
    assert citation["filename"] == "holidays.md"
    # The quote is exactly where the citation says, in the version's text: the cited chunk
    # covers those positions and holds the quote there.
    chunks = client.get(f"/api/v1/documents/{owner['holidays']}/chunks", headers=headers).json()[
        "chunks"
    ]
    covering = [
        chunk
        for chunk in chunks
        if chunk["start_char"] <= citation["start_char"] < citation["end_char"] <= chunk["end_char"]
    ]
    assert covering
    for chunk in covering:
        offset = chunk["start_char"]
        inside = chunk["content"][citation["start_char"] - offset : citation["end_char"] - offset]
        assert inside == citation["quote"]
    answer = body["answer"]
    assert answer[citation["answer_start"] : citation["answer_end"]] == citation["quote"]
    assert [s["supported"] for s in body["segments"]] == [False, True]
    assert any(source["cited"] for source in body["sources"])

    conversations = client.get(f"{CHAT}/conversations", headers=headers).json()
    assert conversations["total"] == 1
    assert conversations["items"][0]["id"] == body["conversation_id"]
    assert conversations["items"][0]["title"] == "How many days of paid holiday do I get?"
    messages = client.get(
        f"{CHAT}/conversations/{body['conversation_id']}/messages", headers=headers
    ).json()
    assert [m["role"] for m in messages["items"]] == ["user", "assistant"]
    saved = messages["items"][1]
    assert (saved["id"], saved["status"], saved["content"]) == (
        body["message_id"],
        "answered",
        answer,
    )
    assert saved["citations"][0]["quote"] == citation["quote"]
    assert saved["citations"][0]["filename"] == "holidays.md"


def test_follow_up_questions_get_the_earlier_exchange(
    client: TestClient, owner: dict, provider: RecordingProvider
) -> None:
    headers = owner["headers"]
    first = _ask(client, headers, question="How many holiday days?")
    second = _ask(
        client, headers, question="Who approves them?", conversation_id=first["conversation_id"]
    )

    assert second["conversation_id"] == first["conversation_id"]
    history = provider.requests[-1].messages
    assert history[0] == {"role": "user", "content": "How many holiday days?"}
    assert history[1] == {"role": "assistant", "content": first["answer"]}
    detail = client.get(f"{CHAT}/conversations/{first['conversation_id']}", headers=headers).json()
    assert detail["message_count"] == 4


def test_answers_say_when_they_are_not_found_unsupported_or_refused(
    client: TestClient, owner: dict, provider: RecordingProvider
) -> None:
    headers = owner["headers"]
    not_found = _ask(client, headers, question="holiday fake:not-found")
    uncited = _ask(client, headers, question="holiday fake:uncited")
    refused = _ask(client, headers, question="holiday fake:refuse")

    assert not_found["status"] == "not_found" and not_found["citations"] == []
    assert uncited["status"] == "partially_supported"
    assert uncited["uncertainty"]["unsupported_segments"]
    assert (refused["status"], refused["answer"]) == ("refused", "")

    # Nothing to search: the model is not asked at all.
    calls = len(provider.requests)
    empty = _ask(client, _login(client), question="How many holiday days?")
    assert empty["status"] == "not_found"
    assert empty["sources"] == [] and empty["cost_usd"] == 0
    assert len(provider.requests) == calls


def test_answers_can_stream_as_server_sent_events(client: TestClient, owner: dict) -> None:
    headers = owner["headers"]
    with client.stream(
        "POST", CHAT, headers=headers, json={"question": "How many holiday days?", "stream": True}
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        raw = "".join(response.iter_text())

    events = [
        (block.split("\n")[0].removeprefix("event: "), json.loads(block.split("\n")[1][6:]))
        for block in raw.strip().split("\n\n")
    ]
    names = [name for name, _ in events]
    assert names[0] == "sources" and names[-1] == "done"
    assert "delta" in names and "citation" in names
    streamed = "".join(data["text"] for name, data in events if name == "delta")
    done = events[-1][1]
    assert streamed == done["answer"]
    assert done["status"] == "answered"
    messages = client.get(
        f"{CHAT}/conversations/{done['conversation_id']}/messages", headers=headers
    ).json()
    assert messages["total"] == 2


def test_conversations_are_private(client: TestClient, owner: dict) -> None:
    body = _ask(client, owner["headers"], question="How many holiday days?")
    other = _login(client)
    conversation = body["conversation_id"]

    assert client.get(f"{CHAT}/conversations", headers=other).json()["total"] == 0
    for path in (
        f"{CHAT}/conversations/{conversation}",
        f"{CHAT}/conversations/{conversation}/messages",
    ):
        assert client.get(path, headers=other).status_code == 404
    continued = client.post(
        CHAT, headers=other, json={"question": "And then?", "conversation_id": conversation}
    )
    assert continued.status_code == 404
    # Their own question cannot reach the first user's documents either.
    assert _ask(client, other, question="How many holiday days?")["status"] == "not_found"


def test_chat_requests_are_checked(client: TestClient, owner: dict) -> None:
    for body in [{"question": " "}, {"question": "x" * 2001}, {"question": "x", "temperature": 1}]:
        assert client.post(CHAT, headers=owner["headers"], json=body).status_code == 422
    assert client.post(CHAT, json={"question": "x"}).status_code == 401
    missing = client.post(
        CHAT, headers=owner["headers"], json={"question": "x", "conversation_id": str(uuid.uuid4())}
    )
    assert missing.status_code == 404


def test_a_model_that_cannot_answer_gives_503_and_saves_nothing(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    with _client(_make_app(test_settings, tmp_path / "uploads", BrokenProvider())) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        plain = client.post(CHAT, headers=headers, json={"question": "How many holiday days?"})
        with client.stream(
            "POST", CHAT, headers=headers, json={"question": "How many days?", "stream": True}
        ) as response:
            raw = "".join(response.iter_text())
        conversations = client.get(f"{CHAT}/conversations", headers=headers).json()["items"]
        counts = [
            client.get(f"{CHAT}/conversations/{c['id']}", headers=headers).json()["message_count"]
            for c in conversations
        ]

    assert plain.status_code == 503
    assert plain.json()["error"]["message"] == ANSWER_UNAVAILABLE
    assert "event: error" in raw and ANSWER_UNAVAILABLE in raw
    assert counts == [0, 0]  # conversations were opened, but no question or answer was saved
