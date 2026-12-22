"""Phase 18 protections without a database: the deadline on streamed answers, JSON-only job
messages, and the database timeouts."""

import asyncio

import pytest

from app.core.config import Settings
from app.db.postgres import PostgresDatabase
from app.generation.providers import LLMUnavailableError
from app.jobs.celery_app import create_celery
from app.services.chat import _until


async def _events(delays: list[float]):
    for delay in delays:
        await asyncio.sleep(delay)
        yield delay


@pytest.mark.anyio
async def test_a_stream_within_its_deadline_passes_every_event() -> None:
    assert [e async for e in _until(_events([0.01, 0.01, 0.01]), 1.0)] == [0.01, 0.01, 0.01]


@pytest.mark.anyio
async def test_a_stream_past_its_deadline_is_cut_off() -> None:
    received = []
    with pytest.raises(LLMUnavailableError, match="in time"):
        async for event in _until(_events([0.01, 5.0]), 0.2):
            received.append(event)
    assert received == [0.01]


def test_job_messages_are_json_only() -> None:
    conf = create_celery(Settings(_env_file=None)).conf
    assert conf.task_serializer == "json" and list(conf.accept_content) == ["json"]


def test_database_connections_have_timeouts(monkeypatch) -> None:
    from app.db import postgres

    captured = {}
    monkeypatch.setattr(postgres, "create_async_engine", lambda url, **kw: captured.update(kw))
    monkeypatch.setattr(postgres, "async_sessionmaker", lambda *a, **kw: None)
    settings = Settings(
        _env_file=None, database_connect_timeout_seconds=3, database_statement_timeout_seconds=45
    )
    PostgresDatabase(settings)
    assert captured["connect_args"] == {
        "connect_timeout": 3,
        "options": "-c statement_timeout=45s",
    }
    assert captured["pool_pre_ping"] and captured["hide_parameters"]
