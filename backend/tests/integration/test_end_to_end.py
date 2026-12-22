"""One user's whole journey through the HTTP API (Phase 19, end to end): register, log in,
upload, wait for processing, read, search four ways, ask (JSON and streaming), read the
conversation, upload a new version, delete, refresh the session and log out."""

import asyncio
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.main import create_app
from tests.pdf_factory import Page, Text, make_pdf

pytestmark = pytest.mark.integration

API = "/api/v1"
PASSWORD = "correct horse battery staple"
GUIDE = (
    b"# Travel guide\n\nBusiness class tickets need approval from a director.\n\n"
    b"Economy tickets are booked by the travel desk.\n"
)


def test_a_user_journey_from_registration_to_logout(
    migrated_database: None, test_settings: Settings, tmp_path: Path
) -> None:
    settings = test_settings.model_copy(update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8})
    app = create_app(settings, storage=LocalFileStorage(tmp_path / "uploads"))
    with TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop}) as client:
        email = f"journey-{uuid.uuid4().hex[:10]}@example.com"
        assert (
            client.post(
                f"{API}/auth/register", json={"email": email, "password": PASSWORD}
            ).status_code
            == 201
        )
        tokens = client.post(
            f"{API}/auth/login", json={"email": email, "password": PASSWORD}
        ).json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        assert client.get(f"{API}/auth/me", headers=headers).json()["email"] == email

        guide = client.post(
            f"{API}/documents/upload", headers=headers, files={"file": ("guide.md", GUIDE)}
        ).json()
        pdf = make_pdf([Page([Text("Hotel rooms are booked for at most five nights.", 72, 700)])])
        hotel = client.post(
            f"{API}/documents/upload", headers=headers, files={"file": ("hotel.pdf", pdf)}
        ).json()
        for document in (guide, hotel):
            status = client.get(f"{API}/documents/{document['id']}/status", headers=headers).json()
            assert status["status"] == "ready"
            assert [j["job_type"] for j in status["jobs"]] == ["ingestion", "embedding"]
        listed = client.get(f"{API}/documents", headers=headers).json()
        assert listed["total"] == 2
        content = client.get(f"{API}/documents/{guide['id']}/content", headers=headers).json()
        assert content["blocks"][0]["text"] == "Travel guide"
        assert (
            client.get(f"{API}/documents/{guide['id']}/chunks", headers=headers).json()["total"]
            >= 1
        )

        question = "Who must approve business class tickets?"
        for path, body in (
            ("/search", {"query": question, "retriever": "dense"}),
            ("/search", {"query": question, "retriever": "sparse"}),
            ("/search/hybrid", {"query": question}),
            ("/search/retrieve", {"query": question}),
        ):
            results = client.post(f"{API}{path}", headers=headers, json=body).json()["results"]
            assert results and results[0]["document_id"] == guide["id"], path

        answer = client.post(f"{API}/chat", headers=headers, json={"question": question}).json()
        assert answer["status"] == "answered" and answer["citations"]
        assert answer["citations"][0]["document_id"] == guide["id"]
        streamed = client.post(
            f"{API}/chat",
            headers=headers,
            json={
                "question": "How are economy tickets booked?",
                "conversation_id": answer["conversation_id"],
                "stream": True,
            },
        )
        assert "event: sources" in streamed.text and "event: done" in streamed.text
        conversations = client.get(f"{API}/chat/conversations", headers=headers).json()
        assert conversations["total"] == 1
        messages = client.get(
            f"{API}/chat/conversations/{answer['conversation_id']}/messages", headers=headers
        ).json()
        assert [m["role"] for m in messages["items"]] == ["user", "assistant", "user", "assistant"]
        assert messages["items"][1]["citations"][0]["source_status"] == "current"

        newer = client.post(
            f"{API}/documents/{guide['id']}/versions",
            headers=headers,
            files={"file": ("guide.md", GUIDE.replace(b"a director", b"the finance team"))},
        )
        assert newer.status_code == 201 and len(newer.json()["versions"]) == 2
        found = client.post(
            f"{API}/search",
            headers=headers,
            json={"query": "finance team approval", "retriever": "sparse"},
        ).json()
        assert "finance team" in found["results"][0]["content"]

        assert client.delete(f"{API}/documents/{hotel['id']}", headers=headers).status_code == 204
        gone = client.post(
            f"{API}/search",
            headers=headers,
            json={"query": "hotel rooms nights", "retriever": "sparse"},
        ).json()
        assert all(r["document_id"] != hotel["id"] for r in gone["results"])

        refreshed = client.post(
            f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refreshed.status_code == 200
        # The old refresh token was rotated away: using it again is refused.
        assert (
            client.post(
                f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
            ).status_code
            == 401
        )
        new_refresh = refreshed.json()["refresh_token"]
        assert (
            client.post(f"{API}/auth/logout", json={"refresh_token": new_refresh}).status_code
            == 204
        )
        assert (
            client.post(f"{API}/auth/refresh", json={"refresh_token": new_refresh}).status_code
            == 401
        )
