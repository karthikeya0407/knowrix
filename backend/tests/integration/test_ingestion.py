"""Processing uploaded documents in the background, end to end, against the real PostgreSQL.

The test client waits for background work after each request, so by the time a request
returns, the document has already been processed.
"""

import asyncio
import io
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import docx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.main import create_app
from app.models import (
    AuditEvent,
    Document,
    DocumentStatus,
    DocumentVersion,
    JobStatus,
    ProcessingJob,
)
from app.services.ingestion import IngestionRunner
from tests.pdf_factory import Grid, Page, Text, make_pdf

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1/documents"


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def app(migrated_database: None, test_settings: Settings, upload_dir: Path) -> FastAPI:
    application = create_app(test_settings, storage=LocalFileStorage(upload_dir))

    # Test-only routes that look at, or change, what the API does not show.
    async def jobs(document_id: uuid.UUID, session: SessionDep) -> list[dict[str, Any]]:
        rows = await session.execute(
            select(ProcessingJob, DocumentVersion.version_number)
            .join(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number, ProcessingJob.created_at)
        )
        return [
            {
                "id": str(job.id),
                "version": number,
                "type": job.job_type,
                "status": job.status,
                "attempts": job.attempts,
                "error": job.error_message,
            }
            for job, number in rows
        ]

    async def interrupt(document_id: uuid.UUID, session: SessionDep) -> None:
        """Make the newest job look as if the server stopped in the middle of it."""
        [job] = (
            await session.scalars(
                select(ProcessingJob)
                .join(DocumentVersion)
                .where(DocumentVersion.document_id == document_id)
                .order_by(DocumentVersion.version_number.desc(), ProcessingJob.created_at.desc())
                .limit(1)
            )
        ).all()
        job.status = JobStatus.RUNNING
        document = await session.get(Document, document_id)
        assert document is not None
        document.status = DocumentStatus.PROCESSING
        await session.commit()

    async def audit(document_id: uuid.UUID, session: SessionDep) -> list[dict[str, Any]]:
        rows = await session.scalars(
            select(AuditEvent)
            .where(AuditEvent.target_id == document_id)
            .order_by(AuditEvent.created_at)
        )
        return [{"action": row.action, "details": row.details} for row in rows]

    async def run_job(job_id: uuid.UUID, request: Request) -> None:
        state = request.app.state
        runner = IngestionRunner(
            state.database.session_factory, state.storage, state.settings, state.embedder
        )
        await runner.run(job_id)

    application.add_api_route("/test/jobs/{document_id}", jobs)
    application.add_api_route("/test/interrupt/{document_id}", interrupt, methods=["POST"])
    application.add_api_route("/test/audit/{document_id}", audit)
    application.add_api_route("/test/run/{job_id}", run_job, methods=["POST"])
    return application


def _client(app: FastAPI) -> TestClient:
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with _client(app) as test_client:
        yield test_client


@pytest.fixture
def headers(client: TestClient) -> dict[str, str]:
    """A fresh user's Authorization header."""
    return _login_as_new_user(client)


def _login_as_new_user(client: TestClient) -> dict[str, str]:
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str, data: bytes) -> str:
    response = client.post(f"{API}/upload", headers=headers, files={"file": (name, data)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _status(client: TestClient, headers: dict[str, str], document_id: str) -> dict[str, Any]:
    return client.get(f"{API}/{document_id}/status", headers=headers).json()


def _content(client: TestClient, headers: dict[str, str], document_id: str, **params: int):
    return client.get(f"{API}/{document_id}/content", headers=headers, params=params)


def _report_pdf() -> bytes:
    pages = []
    for number in range(1, 5):
        items: list[Text | Grid] = [
            Text("ACME Annual Report 2026", 72, 760, size=9),
            Text(f"Page {number} of 4", 280, 30, size=9),
        ]
        if number == 1:
            items += [
                Text("Introduction", 72, 700, size=18),
                Text("Knowrix reads documents.", 72, 670),
                Grid([["Name", "Score"], ["Ada", "91"]], y=600),
            ]
        else:
            items.append(Text(f"Body text on page {number}.", 72, 700))
        pages.append(Page(items))
    return make_pdf(pages, title="Annual Report")


def _word_file() -> bytes:
    document = docx.Document()
    document.add_heading("Holidays", level=1)
    document.add_paragraph("Everyone gets 25 days.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_pdf_is_read_into_blocks_that_remember_page_and_section(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "report.pdf", _report_pdf())

    status = _status(client, headers, document_id)
    assert (status["status"], status["processing_error"]) == ("ready", None)
    content = _content(client, headers, document_id).json()
    assert content["version_number"] == 1
    assert content["page_count"] == 4
    assert content["metadata"]["title"] == "Annual Report"
    assert content["total"] == 6
    # The running header and the page numbers are gone.
    assert [(b["kind"], b["text"], b["page_number"]) for b in content["blocks"]] == [
        ("heading", "Introduction", 1),
        ("paragraph", "Knowrix reads documents.", 1),
        ("table", "Name | Score\nAda | 91", 1),
        ("paragraph", "Body text on page 2.", 2),
        ("paragraph", "Body text on page 3.", 3),
        ("paragraph", "Body text on page 4.", 4),
    ]
    assert {b["section"] for b in content["blocks"]} == {"Introduction"}
    version = client.get(f"{API}/{document_id}", headers=headers).json()["versions"][0]
    assert version["page_count"] == 4


@pytest.mark.parametrize(
    ("name", "data", "first_block"),
    [
        ("handbook.docx", _word_file(), ("heading", "Holidays")),
        ("page.html", b"<title>T</title><h1>Hello</h1><p>World.</p>", ("heading", "Hello")),
        ("notes.md", b"# Notes\n\nSome *text*.", ("heading", "Notes")),
        ("notes.txt", b"Just some text.\n\nAnd more.", ("paragraph", "Just some text.")),
    ],
)
def test_every_supported_format_is_read(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    data: bytes,
    first_block: tuple[str, str],
) -> None:
    document_id = _upload(client, headers, name, data)

    assert _status(client, headers, document_id)["status"] == "ready"
    first = _content(client, headers, document_id).json()["blocks"][0]
    assert (first["kind"], first["text"]) == first_block


@pytest.mark.parametrize(
    ("data", "reason", "words"),
    [
        (make_pdf([Page([Text("x", 72, 700)])], encrypted=True), "encrypted_file", "password"),
        (make_pdf([Page(), Page()]), "needs_ocr", "scanned"),
        (b"%PDF-1.7\nthis is not really a PDF", "corrupt_file", "damaged"),
    ],
)
def test_unreadable_pdf_fails_with_a_reason_the_owner_can_act_on(
    client: TestClient, headers: dict[str, str], data: bytes, reason: str, words: str
) -> None:
    document_id = _upload(client, headers, "problem.pdf", data)

    status = _status(client, headers, document_id)
    assert status["status"] == "failed"
    assert words in status["processing_error"]
    content = _content(client, headers, document_id)
    assert content.status_code == 409
    assert content.json()["error"]["code"] == "conflict"
    [job] = client.get(f"/test/jobs/{document_id}").json()
    assert (job["type"], job["status"], job["attempts"]) == ("ingestion", "failed", 1)
    events = client.get(f"/test/audit/{document_id}").json()
    assert events[-1] == {
        "action": "document.processing_failed",
        "details": {"version": 1, "reason": reason},
    }


def test_partly_scanned_pdf_is_ready_but_marked(
    client: TestClient, headers: dict[str, str]
) -> None:
    pdf = make_pdf([Page([Text("Readable page.", 72, 700)]), Page()])
    document_id = _upload(client, headers, "mixed.pdf", pdf)

    metadata = _content(client, headers, document_id).json()["metadata"]

    assert _status(client, headers, document_id)["status"] == "ready"
    assert metadata["needs_ocr"] is True
    assert metadata["pages_without_text"] == [2]


def test_processed_event_is_audited_without_any_document_text(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "secret.txt", b"Top secret plans.")

    events = client.get(f"/test/audit/{document_id}").json()

    assert [event["action"] for event in events] == ["document.uploaded", "document.processed"]
    assert events[-1]["details"] == {
        "version": 1,
        "blocks": 1,
        "chunks": 1,
        "embedded": 1,
        "pages": None,
        "needs_ocr": False,
        "duplicate": False,
    }
    assert "secret" not in str(events).lower()


def test_same_text_in_another_of_your_documents_is_pointed_out(client: TestClient) -> None:
    alice = _login_as_new_user(client)
    bob = _login_as_new_user(client)
    first = _upload(client, alice, "hello.txt", b"Hello world.\n\nSecond part.")
    # A different file (Markdown, extra spaces) with the same text once cleaned.
    second = _upload(client, alice, "hello.md", b"Hello   world.\n\n\n\nSecond part.\n")
    bobs = _upload(client, bob, "hello.txt", b"Hello world.\n\nSecond part.")

    assert _content(client, alice, second).json()["metadata"]["duplicate_of"] == first
    assert "duplicate_of" not in _content(client, alice, first).json()["metadata"]
    # Other people's documents are never compared with yours.
    assert "duplicate_of" not in _content(client, bob, bobs).json()["metadata"]


def test_content_is_paged_in_reading_order(client: TestClient, headers: dict[str, str]) -> None:
    text = "\n\n".join(f"Paragraph {n}." for n in range(5)).encode()
    document_id = _upload(client, headers, "many.txt", text)

    page = _content(client, headers, document_id, limit=2, offset=1).json()

    assert page["total"] == 5
    assert (page["limit"], page["offset"]) == (2, 1)
    assert [b["block_index"] for b in page["blocks"]] == [1, 2]
    assert [b["text"] for b in page["blocks"]] == ["Paragraph 1.", "Paragraph 2."]
    assert page["blocks"][0]["start_char"] == len("Paragraph 0.") + 2


def test_failed_document_can_be_processed_again(
    app: FastAPI, client: TestClient, headers: dict[str, str]
) -> None:
    runner = app.state.job_runners.ingestion
    settings = runner.settings
    runner.settings = settings.model_copy(update={"ingestion_max_pages": 1})
    pdf = make_pdf([Page([Text("One.", 72, 700)]), Page([Text("Two.", 72, 700)])])
    document_id = _upload(client, headers, "two-pages.pdf", pdf)
    assert "2 pages" in _status(client, headers, document_id)["processing_error"]

    runner.settings = settings
    response = client.post(f"{API}/{document_id}/process", headers=headers)

    assert response.status_code == 202
    assert response.json()["status"] == "uploaded"  # what it was when the request returned
    assert _status(client, headers, document_id)["status"] == "ready"
    # A new job with its own tries; the failed one stays as history.
    jobs = client.get(f"/test/jobs/{document_id}").json()
    assert [(j["type"], j["status"], j["attempts"]) for j in jobs] == [
        ("ingestion", "failed", 1),
        ("ingestion", "succeeded", 1),
        ("embedding", "succeeded", 1),
    ]
    status = _status(client, headers, document_id)
    assert [j["job_type"] for j in status["jobs"]] == ["ingestion", "ingestion", "embedding"]
    assert status["jobs"][0]["error_code"] == "too_large"
    actions = [e["action"] for e in client.get(f"/test/audit/{document_id}").json()]
    assert actions[-2:] == ["document.processing_requested", "document.processed"]


def test_document_being_processed_cannot_be_started_again(
    client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "notes.txt", b"Some notes.")
    client.post(f"/test/interrupt/{document_id}")

    started_again = client.post(f"{API}/{document_id}/process", headers=headers)
    content = _content(client, headers, document_id)

    assert started_again.status_code == 409
    assert "already being processed" in started_again.json()["error"]["message"]
    assert content.status_code == 409
    assert "processing" in content.json()["error"]["message"]


def test_jobs_stopped_by_a_restart_are_marked_failed_at_startup(
    app: FastAPI, client: TestClient, headers: dict[str, str]
) -> None:
    document_id = _upload(client, headers, "notes.txt", b"Some notes.")
    client.post(f"/test/interrupt/{document_id}")

    with _client(app):  # starting the app again runs the startup code
        pass

    status = _status(client, headers, document_id)
    assert status["status"] == "failed"
    assert "restarted" in status["processing_error"]
    # And it can be started again.
    client.post(f"{API}/{document_id}/process", headers=headers)
    assert _status(client, headers, document_id)["status"] == "ready"


def test_newest_version_decides_the_status_and_the_content(
    client: TestClient, headers: dict[str, str]
) -> None:
    first = make_pdf([Page([Text("First edition.", 72, 700)])])
    document_id = _upload(client, headers, "book.pdf", first)
    versions = f"{API}/{document_id}/versions"

    second = make_pdf([Page([Text("Second edition.", 72, 700)])])
    client.post(versions, headers=headers, files={"file": ("book.pdf", second)})
    content = _content(client, headers, document_id).json()
    assert (content["version_number"], content["blocks"][0]["text"]) == (2, "Second edition.")

    locked = make_pdf([Page([Text("Third edition.", 72, 700)])], encrypted=True)
    client.post(versions, headers=headers, files={"file": ("book.pdf", locked)})
    assert _status(client, headers, document_id)["status"] == "failed"
    jobs = client.get(f"/test/jobs/{document_id}").json()
    # Each version: reading (ingestion), then vectors (embedding); the locked file stops
    # at the first job.
    assert [(j["version"], j["type"], j["status"]) for j in jobs] == [
        (1, "ingestion", "succeeded"),
        (1, "embedding", "succeeded"),
        (2, "ingestion", "succeeded"),
        (2, "embedding", "succeeded"),
        (3, "ingestion", "failed"),
    ]


def test_missing_stored_file_fails_with_a_clear_reason(
    client: TestClient, headers: dict[str, str], upload_dir: Path
) -> None:
    document_id = _upload(client, headers, "notes.txt", b"Some notes.")
    for stored in upload_dir.rglob("*.txt"):
        stored.unlink()

    client.post(f"{API}/{document_id}/process", headers=headers)

    status = _status(client, headers, document_id)
    assert status["status"] == "failed"
    assert "missing" in status["processing_error"]


def test_job_that_no_longer_exists_is_ignored(client: TestClient) -> None:
    # E.g. the document was deleted before its job started.
    response = client.post(f"/test/run/{uuid.uuid4()}")

    assert response.status_code == 200
