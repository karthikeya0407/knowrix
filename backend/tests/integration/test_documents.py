"""The document endpoints, end to end, against the real PostgreSQL and a temporary folder."""

import asyncio
import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.db.session import SessionDep
from app.main import MULTIPART_OVERHEAD_BYTES, create_app
from app.models import AuditEvent, Role, User
from tests.pdf_factory import Page, Text, make_pdf

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
MAX_UPLOAD_BYTES = 50_000
PDF = make_pdf([Page([Text("A test document.", 72, 700)])])
PDF_V2 = make_pdf([Page([Text("A test document, second edition.", 72, 700)])])


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def app(migrated_database: None, test_settings: Settings, upload_dir: Path) -> FastAPI:
    settings = test_settings.model_copy(update={"max_upload_bytes": MAX_UPLOAD_BYTES})
    application = create_app(settings, storage=LocalFileStorage(upload_dir))

    # Test-only routes: make a user an administrator, and list the audit actions.
    async def make_admin(email: str, session: SessionDep) -> None:
        admin_role = select(Role.id).where(Role.name == "administrator").scalar_subquery()
        await session.execute(update(User).where(User.email == email).values(role_id=admin_role))
        await session.commit()

    async def audit_actions(session: SessionDep) -> list[str]:
        rows = await session.scalars(select(AuditEvent.action).order_by(AuditEvent.created_at))
        return list(rows)

    application.add_api_route("/test/admins/{email}", make_admin, methods=["POST"])
    application.add_api_route("/test/audit", audit_actions)
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(
        app, backend_options={"loop_factory": asyncio.SelectorEventLoop}
    ) as test_client:
        yield test_client


def _login_as_new_user(client: TestClient) -> tuple[str, dict[str, str]]:
    """Register a fresh user and return their email and Authorization header."""
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return email, {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _upload(client: TestClient, headers: dict[str, str], name: str = "paper.pdf", data=PDF):
    return client.post("/api/v1/documents/upload", headers=headers, files={"file": (name, data)})


def _stored_files(upload_dir: Path) -> list[Path]:
    return [path for path in upload_dir.rglob("*") if path.is_file()] if upload_dir.exists() else []


def test_upload_creates_a_document_with_its_first_version(
    client: TestClient, upload_dir: Path
) -> None:
    _, headers = _login_as_new_user(client)

    response = _upload(client, headers, name="Annual Report.pdf")

    assert response.status_code == 201
    document = response.json()
    assert document["title"] == "Annual Report"
    assert document["original_filename"] == "Annual Report.pdf"
    assert document["content_type"] == "application/pdf"
    assert document["status"] == "uploaded"
    assert [v["version_number"] for v in document["versions"]] == [1]
    assert document["versions"][0]["content_hash"] == hashlib.sha256(PDF).hexdigest()
    assert document["versions"][0]["file_size_bytes"] == len(PDF)
    assert "storage_path" not in response.text
    # Stored under a generated name inside the document's folder, never the client's name.
    [stored] = _stored_files(upload_dir)
    assert stored.parent.name == document["id"]
    assert stored.name != "Annual Report.pdf"
    assert stored.read_bytes() == PDF


def test_upload_needs_a_login(client: TestClient) -> None:
    response = client.post("/api/v1/documents/upload", files={"file": ("paper.pdf", PDF)})

    assert response.status_code == 401


def test_upload_uses_the_given_title(client: TestClient) -> None:
    _, headers = _login_as_new_user(client)

    response = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("paper.pdf", PDF)},
        data={"title": "My paper"},
    )

    assert response.json()["title"] == "My paper"


@pytest.mark.parametrize(
    ("name", "data", "status_code", "code"),
    [
        ("tool.exe", b"MZ\x90\x00", 415, "unsupported_file_type"),
        ("disguised.pdf", b"MZ\x90\x00", 415, "unsupported_file_type"),
        ("empty.txt", b"", 422, "invalid_file"),
        ("big.txt", b"x" * (MAX_UPLOAD_BYTES + 1), 413, "payload_too_large"),
    ],
)
def test_bad_uploads_are_refused_and_nothing_is_stored(
    client: TestClient, upload_dir: Path, name: str, data: bytes, status_code: int, code: str
) -> None:
    _, headers = _login_as_new_user(client)

    response = _upload(client, headers, name=name, data=data)

    assert response.status_code == status_code
    assert response.json()["error"]["code"] == code
    assert _stored_files(upload_dir) == []
    assert client.get("/api/v1/documents", headers=headers).json()["total"] == 0


def test_huge_request_is_stopped_while_it_arrives(client: TestClient) -> None:
    _, headers = _login_as_new_user(client)
    huge = b"x" * (MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD_BYTES + 1)

    response = _upload(client, headers, name="huge.txt", data=huge)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_path_in_the_file_name_cannot_escape_the_upload_folder(
    client: TestClient, upload_dir: Path
) -> None:
    _, headers = _login_as_new_user(client)

    response = _upload(client, headers, name="../../outside.pdf")

    assert response.status_code == 201
    assert response.json()["original_filename"] == "outside.pdf"
    [stored] = _stored_files(upload_dir)
    assert stored.is_relative_to(upload_dir)


def test_users_only_see_their_own_documents(client: TestClient) -> None:
    _, alice = _login_as_new_user(client)
    _, bob = _login_as_new_user(client)
    document_id = _upload(client, alice).json()["id"]

    alice_list = client.get("/api/v1/documents", headers=alice).json()
    bob_list = client.get("/api/v1/documents", headers=bob).json()

    assert [d["id"] for d in alice_list["items"]] == [document_id]
    assert bob_list == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_someone_elses_document_looks_like_it_does_not_exist(client: TestClient) -> None:
    _, alice = _login_as_new_user(client)
    _, bob = _login_as_new_user(client)
    document_id = _upload(client, alice).json()["id"]
    url = f"/api/v1/documents/{document_id}"

    responses = [
        client.get(url, headers=bob),
        client.get(f"{url}/status", headers=bob),
        client.get(f"{url}/content", headers=bob),
        client.post(f"{url}/process", headers=bob),
        client.post(f"{url}/versions", headers=bob, files={"file": ("v2.pdf", PDF_V2)}),
        client.delete(url, headers=bob),
    ]

    assert [r.status_code for r in responses] == [404, 404, 404, 404, 404, 404]
    assert client.get(url, headers=alice).status_code == 200  # still there


def test_administrators_can_see_every_document(client: TestClient) -> None:
    _, alice = _login_as_new_user(client)
    admin_email, admin = _login_as_new_user(client)
    client.post(f"/test/admins/{admin_email}")
    document_id = _upload(client, alice).json()["id"]

    response = client.get(f"/api/v1/documents/{document_id}", headers=admin)

    assert response.status_code == 200


def test_list_is_paged_newest_first(client: TestClient) -> None:
    _, headers = _login_as_new_user(client)
    ids = [
        _upload(client, headers, name=f"note-{n}.txt", data=f"note {n}".encode()).json()["id"]
        for n in range(3)
    ]

    page = client.get("/api/v1/documents", headers=headers, params={"limit": 2, "offset": 1})

    assert page.json()["total"] == 3
    assert [d["id"] for d in page.json()["items"]] == [ids[1], ids[0]]


def test_new_versions_are_numbered_and_duplicates_refused(client: TestClient) -> None:
    _, headers = _login_as_new_user(client)
    document_id = _upload(client, headers).json()["id"]
    url = f"/api/v1/documents/{document_id}/versions"

    second = client.post(url, headers=headers, files={"file": ("paper-v2.pdf", PDF_V2)})
    duplicate = client.post(url, headers=headers, files={"file": ("again.pdf", PDF_V2)})
    other_type = client.post(url, headers=headers, files={"file": ("notes.txt", b"text")})

    assert second.status_code == 201
    assert [v["version_number"] for v in second.json()["versions"]] == [1, 2]
    assert second.json()["original_filename"] == "paper-v2.pdf"
    assert duplicate.status_code == 409
    assert other_type.status_code == 422
    assert other_type.json()["error"]["code"] == "invalid_file"


def test_status_shows_ready_once_the_text_has_been_read(client: TestClient) -> None:
    _, headers = _login_as_new_user(client)
    document_id = _upload(client, headers).json()["id"]

    # The test client waits for background work, so processing has finished by now.
    response = client.get(f"/api/v1/documents/{document_id}/status", headers=headers)

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["processing_error"] is None


def test_delete_removes_the_document_and_its_files(client: TestClient, upload_dir: Path) -> None:
    _, headers = _login_as_new_user(client)
    document_id = _upload(client, headers).json()["id"]
    client.post(
        f"/api/v1/documents/{document_id}/versions",
        headers=headers,
        files={"file": ("v2.pdf", PDF_V2)},
    )
    assert len(_stored_files(upload_dir)) == 2

    response = client.delete(f"/api/v1/documents/{document_id}", headers=headers)

    assert response.status_code == 204
    assert client.get(f"/api/v1/documents/{document_id}", headers=headers).status_code == 404
    assert _stored_files(upload_dir) == []


def test_document_actions_are_recorded_in_the_audit_log(client: TestClient) -> None:
    _, headers = _login_as_new_user(client)
    document_id = _upload(client, headers).json()["id"]
    client.post(
        f"/api/v1/documents/{document_id}/versions",
        headers=headers,
        files={"file": ("v2.pdf", PDF_V2)},
    )
    client.delete(f"/api/v1/documents/{document_id}", headers=headers)

    actions = client.get("/test/audit").json()

    assert "document.uploaded" in actions
    assert "document.version_added" in actions
    assert "document.deleted" in actions
