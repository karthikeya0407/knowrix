"""Phase 17 end to end (TD-089): one trace per request with a span for every step, GenAI
attributes on the model call, jobs in the upload's trace, no private text in any span, the
metrics endpoint and the health gauges."""

import asyncio
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr

from app.core.config import Settings
from app.core.storage import LocalFileStorage
from app.core.telemetry import add_span_processor, setup_telemetry
from app.main import create_app

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
API = "/api/v1"
SECRET_SENTENCE = "Purple elephants guard the observability vault every Tuesday."
QUESTION = "Who guards the observability vault on Tuesday?"


@pytest.fixture(scope="module")
def spans() -> InMemorySpanExporter:
    exporter = InMemorySpanExporter()
    setup_telemetry(Settings(_env_file=None), "knowrix-api")  # no-op if already set up
    add_span_processor(SimpleSpanProcessor(exporter))
    return exporter


@pytest.fixture
def client(
    migrated_database: None, test_settings: Settings, tmp_path: Path, spans
) -> Iterator[TestClient]:
    settings = test_settings.model_copy(update={"chunk_size_tokens": 40, "chunk_overlap_tokens": 8})
    application = create_app(settings, storage=LocalFileStorage(tmp_path / "uploads"))
    with TestClient(
        application, backend_options={"loop_factory": asyncio.SelectorEventLoop}
    ) as test:
        yield test


def _login(client: TestClient) -> dict[str, str]:
    email = f"otel-{uuid.uuid4().hex[:12]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": PASSWORD})
    tokens = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {tokens.json()['access_token']}"}


def _trace(spans: InMemorySpanExporter, trace_id: str) -> list:
    return [s for s in spans.get_finished_spans() if format(s.context.trace_id, "032x") == trace_id]


def test_a_chat_request_is_one_trace_with_a_span_per_step(
    client: TestClient, spans: InMemorySpanExporter
) -> None:
    headers = _login(client)
    upload = client.post(
        f"{API}/documents/upload",
        headers=headers,
        files={"file": ("vault.md", f"# Vault\n\n{SECRET_SENTENCE}\n".encode())},
    )
    assert upload.status_code == 201
    spans.clear()

    response = client.post(f"{API}/chat", headers=headers, json={"question": QUESTION})
    assert response.status_code == 200
    trace_id = response.headers["X-Trace-ID"]
    recorded = _trace(spans, trace_id)
    names = {s.name for s in recorded}
    assert {
        "POST /api/v1/chat",
        "retrieval.hybrid",
        "retrieval.dense",
        "embeddings hashing-v1",
        "retrieval.sparse",
        "retrieval.fusion",
        "retrieval.rerank",
        "answer.context",
        "chat fake-llm-v1",
    } <= names
    assert any(s.attributes.get("db.system") == "postgresql" for s in recorded)

    server = next(s for s in recorded if s.name == "POST /api/v1/chat")
    assert server.attributes["knowrix.request_id"] == response.headers["X-Request-ID"]
    model = next(s for s in recorded if s.name == "chat fake-llm-v1")
    attributes = dict(model.attributes)
    assert attributes["gen_ai.operation.name"] == "chat"
    assert attributes["gen_ai.provider.name"] == "knowrix.fake"
    assert attributes["gen_ai.request.model"] == "fake-llm-v1"
    assert attributes["gen_ai.response.finish_reasons"] == ("end_turn",)
    assert attributes["gen_ai.usage.input_tokens"] > 0
    assert attributes["gen_ai.usage.output_tokens"] > 0

    # Nothing private in any span: not the question, not the document, not the answer.
    answer = response.json()["answer"]
    for span in recorded:
        for value in span.attributes.values():
            text = str(value)
            assert QUESTION not in text and "Purple elephants" not in text
            assert answer not in text


def test_processing_jobs_continue_the_upload_trace(
    client: TestClient, spans: InMemorySpanExporter
) -> None:
    headers = _login(client)
    spans.clear()
    upload = client.post(
        f"{API}/documents/upload",
        headers=headers,
        files={"file": ("notes.md", b"# Notes\n\nSome notes here.\n")},
    )
    names = {s.name for s in _trace(spans, upload.headers["X-Trace-ID"])}
    assert {"POST /api/v1/documents/upload", "job.ingestion", "job.embedding"} <= names
    assert "embeddings hashing-v1" in names


def test_errors_have_trace_ids_and_are_counted(client: TestClient) -> None:
    missing = client.get(f"{API}/documents/{uuid.uuid4()}", headers=_login(client))
    assert missing.status_code == 404
    assert len(missing.headers["X-Trace-ID"]) == 32
    metrics = client.get("/metrics").text
    assert 'knowrix_errors_total{code="not_found",http_response_status_code="404"' in metrics


def test_the_metrics_endpoint_shows_steps_tokens_answers_and_health(client: TestClient) -> None:
    headers = _login(client)
    client.post(
        f"{API}/documents/upload",
        headers=headers,
        files={"file": ("a.md", b"# A\n\nAlpha beta gamma.\n")},
    )
    client.post(f"{API}/chat", headers=headers, json={"question": "What is alpha beta gamma?"})
    text = client.get("/metrics").text
    for name in (
        "knowrix_step_duration_seconds_bucket",
        'step="rerank"',
        'step="job.ingestion"',
        "gen_ai_client_token_usage",
        "gen_ai_client_operation_duration_seconds",
        "knowrix_answers_total",
        "knowrix_jobs_total",
        'knowrix_dependency_up{dependency="database"',
        "http_server_request_duration_seconds",
    ):
        assert name in text, name
    assert "Alpha beta" not in text and PASSWORD not in text
    database_up = [
        line
        for line in text.splitlines()
        if line.startswith('knowrix_dependency_up{dependency="database"')
    ]
    assert database_up and database_up[0].endswith(" 1.0")


def test_the_metrics_endpoint_can_require_a_token(
    migrated_database: None, test_settings: Settings, tmp_path: Path, spans
) -> None:
    settings = test_settings.model_copy(
        update={"metrics_token": SecretStr("metrics-token-for-tests")}
    )
    application = create_app(settings, storage=LocalFileStorage(tmp_path / "uploads"))
    with TestClient(
        application, backend_options={"loop_factory": asyncio.SelectorEventLoop}
    ) as client:
        assert client.get("/metrics").status_code == 401
        assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
        ok = client.get("/metrics", headers={"Authorization": "Bearer metrics-token-for-tests"})
        assert ok.status_code == 200 and "knowrix" in ok.text
