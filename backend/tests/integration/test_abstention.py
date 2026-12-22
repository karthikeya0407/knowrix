"""Phase 13 end to end (TD-084): answers withheld for weak evidence, unknown words or
unverifiable citations; sources that disagree; old and superseded sources; citation
passages. Real database, the word-overlap reranker and the stand-in model."""

import asyncio
import json
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, update

from app.api.dependencies import SessionDep
from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.generation.abstention import WITHHELD_DETAIL
from app.generation.prompts import NOT_FOUND_SENTENCE
from app.generation.providers import FakeLLMProvider
from app.main import create_app
from app.models import DocumentVersion, Message

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
CHAT = "/api/v1/chat"

HOLIDAYS = """# Holidays

Everyone gets 25 days of paid holiday each year. Holidays must be requested two weeks in
advance, and the team lead approves holiday requests within three working days.
"""
HOLIDAYS_2027 = """# Holidays from 2027

From 2027, everyone gets 30 days of paid holiday each year.
"""
# The word-overlap stand-in scores the share of the question's words found in a chunk (0–1).
THRESHOLDS = {"word-overlap-v1": {"abstain_below": 0.3, "weak_below": 0.6}}


class RecordingProvider(FakeLLMProvider):
    def __init__(self) -> None:
        self.requests = []

    async def stream(self, request):
        self.requests.append(request)
        async for event in super().stream(request):
            yield event


def _make_app(settings: Settings, upload_dir: Path, provider: Any) -> FastAPI:
    settings = settings.model_copy(
        update={
            "chunk_size_tokens": 40,
            "chunk_overlap_tokens": 8,
            "evidence_thresholds": THRESHOLDS,
        }
    )
    application = create_app(settings, storage=LocalFileStorage(upload_dir), llm_provider=provider)

    async def age_document(document_id: uuid.UUID, days: int, session: SessionDep) -> None:
        await session.execute(
            update(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .values(created_at=func.now() - timedelta(days=days))
        )
        await session.commit()

    async def withheld(message_id: uuid.UUID, session: SessionDep) -> dict:
        message = await session.get(Message, message_id)
        return {"withheld": message.generation_metadata.get("withheld_answer")}

    application.add_api_route("/test/age/{document_id}/{days}", age_document, methods=["POST"])
    application.add_api_route("/test/withheld/{message_id}", withheld, methods=["GET"])
    return application


@pytest.fixture
def provider() -> RecordingProvider:
    return RecordingProvider()


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path, provider: RecordingProvider
) -> Iterator[TestClient]:
    app = _make_app(test_settings, tmp_path / "uploads", provider)
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as test:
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


def _ask(client: TestClient, headers: dict[str, str], question: str, **body: Any) -> dict:
    response = client.post(CHAT, headers=headers, json={"question": question, **body})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def owner(client: TestClient) -> dict[str, Any]:
    headers = _login(client)
    return {"headers": headers, "holidays": _upload(client, headers, "holidays.md", HOLIDAYS)}


def test_strong_evidence_is_answered_with_its_measurements(client: TestClient, owner: dict) -> None:
    body = _ask(client, owner["headers"], "paid holiday days each year")
    assert body["status"] == "answered" and body["abstention"] is None
    evidence = body["evidence"]
    assert evidence["level"] == "sufficient"
    assert evidence["scorer"] == "word-overlap-v1"
    assert evidence["thresholds"] == THRESHOLDS["word-overlap-v1"]
    assert evidence["top_score"] == 1.0 and evidence["term_coverage"] == 1.0
    assert body["uncertainty"]["evidence_level"] == "sufficient"


def test_weak_evidence_is_withheld_without_asking_the_model(
    client: TestClient, owner: dict, provider: RecordingProvider
) -> None:
    calls = len(provider.requests)
    body = _ask(client, owner["headers"], "What is the refund policy for annual subscriptions?")
    assert len(provider.requests) == calls  # not asked
    assert body["status"] == "not_found" and body["citations"] == []
    assert body["abstention"]["reason"] == "low_relevance"
    assert body["answer"].startswith(NOT_FOUND_SENTENCE)
    assert body["evidence"]["level"] == "insufficient"
    assert body["stop_reason"] == "not_asked" and body["cost_usd"] == 0
    assert body["conflicts"] == []


def test_a_word_no_document_mentions_stops_a_weakly_supported_answer(
    client: TestClient, owner: dict, provider: RecordingProvider
) -> None:
    headers = owner["headers"]
    calls = len(provider.requests)
    unknown = _ask(client, headers, "How many holiday days for Kubernetes?")
    assert unknown["evidence"]["level"] == "weak"
    assert unknown["evidence"]["unknown_terms"] == ["kubernetes"]
    assert unknown["abstention"]["reason"] == "unknown_terms"
    assert '"kubernetes"' in unknown["answer"]
    assert len(provider.requests) == calls

    # Weak, but every word occurs in the documents: answered, and marked as weak.
    weak = _ask(client, headers, "How many holiday days does the team lead get?")
    assert weak["evidence"]["level"] == "weak" and weak["evidence"]["unknown_terms"] == []
    assert weak["abstention"] is None and weak["status"] == "answered"
    assert any("weakly related" in note for note in weak["uncertainty"]["notes"])
    assert len(provider.requests) == calls + 1


def test_an_answer_without_one_valid_citation_is_withheld(client: TestClient, owner: dict) -> None:
    headers = owner["headers"]
    body = _ask(client, headers, "paid holiday days each year fake:bad-citation")
    assert body["status"] == "not_found" and body["citations"] == []
    assert body["abstention"] == {"reason": "no_valid_citations", "detail": WITHHELD_DETAIL}
    assert body["answer"] == f"{NOT_FOUND_SENTENCE} {WITHHELD_DETAIL}"
    assert body["uncertainty"]["citations_rejected"] == 1
    # The draft is kept for review, never shown.
    kept = client.get(f"/test/withheld/{body['message_id']}").json()["withheld"]
    assert kept == "Every employee receives a company car after one year."
    messages = client.get(
        f"{CHAT}/conversations/{body['conversation_id']}/messages", headers=headers
    ).json()["items"]
    assert messages[1]["abstention"]["reason"] == "no_valid_citations"
    assert "company car" not in messages[1]["content"]

    # The model's own "not found" is an abstention too.
    not_found = _ask(client, headers, "paid holiday days each year fake:not-found")
    assert not_found["abstention"]["reason"] == "model_not_found"


def test_sources_that_disagree_are_reported_with_the_newer_one(
    client: TestClient, owner: dict, provider: RecordingProvider
) -> None:
    headers = owner["headers"]
    _upload(client, headers, "holidays-2027.md", HOLIDAYS_2027)
    body = _ask(client, headers, "How many days of paid holiday each year?")
    [conflict] = body["conflicts"]
    assert conflict["kind"] == "different_values"
    files = {s["number"]: s["filename"] for s in body["sources"]}
    sides = {files[conflict["first"]["source"]], files[conflict["second"]["source"]]}
    assert sides == {"holidays.md", "holidays-2027.md"}
    assert files[conflict["newer_source"]] == "holidays-2027.md"
    assert any("may disagree" in note for note in body["uncertainty"]["notes"])
    # The model is told when each source was uploaded.
    documents = [
        b for b in provider.requests[-1].messages[-1]["content"] if b["type"] == "document"
    ]
    assert all('"uploaded": "' in d["context"] for d in documents)


def test_old_sources_are_marked_and_superseded_citations_are_flagged(
    client: TestClient, owner: dict
) -> None:
    headers = owner["headers"]
    client.post(f"/test/age/{owner['holidays']}/400")
    body = _ask(client, headers, "paid holiday days each year")
    sources = body["sources"]
    assert all(source["stale"] and source["uploaded_at"] for source in sources)
    assert body["uncertainty"]["stale_sources"] == [source["number"] for source in sources]
    assert any("out of date" in note for note in body["uncertainty"]["notes"])
    [citation] = body["citations"]
    assert citation["source_status"] == "current"
    assert citation["quote"] in citation["passage"]

    # A newer version replaces the cited one: the stored citation says so.
    response = client.post(
        f"/api/v1/documents/{owner['holidays']}/versions",
        headers=headers,
        files={"file": ("holidays.md", HOLIDAYS_2027.encode())},
    )
    assert response.status_code == 201, response.text
    messages = client.get(
        f"{CHAT}/conversations/{body['conversation_id']}/messages", headers=headers
    ).json()["items"]
    [stored] = messages[1]["citations"]
    assert stored["source_status"] == "superseded"
    assert stored["passage"] == citation["passage"]

    # Deleted: the citation keeps its quote and passage.
    assert (
        client.delete(f"/api/v1/documents/{owner['holidays']}", headers=headers).status_code == 204
    )
    messages = client.get(
        f"{CHAT}/conversations/{body['conversation_id']}/messages", headers=headers
    ).json()["items"]
    [stored] = messages[1]["citations"]
    assert stored["source_status"] == "deleted" and stored["passage"] == citation["passage"]


def test_a_streamed_abstention_ends_with_its_reason(client: TestClient, owner: dict) -> None:
    with client.stream(
        "POST",
        CHAT,
        headers=owner["headers"],
        json={"question": "What is the refund policy for annual subscriptions?", "stream": True},
    ) as response:
        events = [
            (block.split("\n")[0][7:], json.loads(block.split("\n")[1][6:]))
            for block in response.read().decode().strip().split("\n\n")
        ]
    assert [name for name, _ in events] == ["sources", "delta", "done"]
    assert events[1][1]["text"].startswith(NOT_FOUND_SENTENCE)
    assert events[2][1]["abstention"]["reason"] == "low_relevance"


def test_abstention_can_be_switched_off(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    settings = test_settings.model_copy(update={"evidence_abstention_enabled": False})
    with TestClient(
        _make_app(settings, tmp_path / "uploads", FakeLLMProvider()),
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
    ) as client:
        headers = _login(client)
        _upload(client, headers, "holidays.md", HOLIDAYS)
        body = _ask(client, headers, "What is the refund policy for annual subscriptions?")
        assert body["evidence"]["level"] == "insufficient" and body["abstention"] is None
        # Nothing to search is still answered without the model.
        empty = _ask(client, _login(client), "How many holiday days?")
        assert empty["abstention"]["reason"] == "no_results"
