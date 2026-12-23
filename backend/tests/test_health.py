"""Tests for the health endpoints: liveness, readiness, and the database readiness check."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.postgres import PostgresDatabase
from app.main import create_app
from tests.fakes import FakeDatabase


def test_liveness_returns_service_details(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Knowrix",
        "version": "0.1.0",
        "environment": "test",
        "commit": None,
    }


def test_readiness_is_ready_when_database_is_reachable(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert list(body["checks"]) == ["database"]
    assert body["checks"]["database"]["status"] == "ok"


def test_readiness_is_ready_when_no_checks_are_registered(app: FastAPI, client: TestClient) -> None:
    app.state.readiness_checks.clear()

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {}}


def test_readiness_returns_503_when_database_is_down(
    client: TestClient, database: FakeDatabase
) -> None:
    database.fail_with = ConnectionRefusedError("db.internal:5432 refused")

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    check = response.json()["checks"]["database"]
    assert check["status"] == "error"
    assert check["error"] == "ConnectionRefusedError"
    # The exception message names an internal host, so it must never reach the client.
    assert "db.internal" not in response.text


def test_readiness_times_out_a_hanging_check(
    client: TestClient, database: FakeDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Shrink the 2-second timeout so this test stays fast.
    monkeypatch.setattr("app.api.v1.endpoints.health.CHECK_TIMEOUT_SECONDS", 0.05)
    database.delay = 5

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["database"]["error"] == "TimeoutError"


def test_database_is_closed_on_shutdown(app: FastAPI, database: FakeDatabase) -> None:
    with TestClient(app):
        assert database.closed is False

    assert database.closed is True


def test_app_uses_postgres_by_default(settings: Settings) -> None:
    # Building the app must not connect yet, so this works even without Docker.
    application = create_app(settings)

    assert isinstance(application.state.database, PostgresDatabase)
    assert "database" in application.state.readiness_checks
