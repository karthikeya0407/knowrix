"""Tests for the health endpoints: liveness, readiness, and the database readiness check."""

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.interface import attach_database


class FakeDatabase:
    """Stands in for a real database. `fail_with` makes ping() raise; `delay` makes it slow."""

    def __init__(self, fail_with: Exception | None = None, delay: float = 0.0) -> None:
        self.fail_with = fail_with
        self.delay = delay
        self.closed = False

    async def ping(self) -> None:
        await asyncio.sleep(self.delay)
        if self.fail_with is not None:
            raise self.fail_with

    async def close(self) -> None:
        self.closed = True


def test_liveness_returns_service_details(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Knowrix",
        "version": "0.1.0",
        "environment": "test",
    }


def test_readiness_is_ready_when_no_checks_are_registered(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {}}


def test_readiness_is_ready_when_database_is_reachable(app: FastAPI, client: TestClient) -> None:
    attach_database(app, FakeDatabase())

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "ok"


def test_readiness_returns_503_when_database_is_down(app: FastAPI, client: TestClient) -> None:
    refused = ConnectionRefusedError("db.internal:5432 refused")
    attach_database(app, FakeDatabase(fail_with=refused))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    check = response.json()["checks"]["database"]
    assert check["status"] == "error"
    assert check["error"] == "ConnectionRefusedError"
    # The exception message names an internal host, so it must never reach the client.
    assert "db.internal" not in response.text


def test_readiness_times_out_a_hanging_check(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Shrink the 2-second timeout so this test stays fast.
    monkeypatch.setattr("app.api.v1.endpoints.health.CHECK_TIMEOUT_SECONDS", 0.05)
    attach_database(app, FakeDatabase(delay=5))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["database"]["error"] == "TimeoutError"


def test_database_is_closed_on_shutdown(app: FastAPI) -> None:
    database = FakeDatabase()
    attach_database(app, database)

    with TestClient(app):
        assert database.closed is False

    assert database.closed is True
