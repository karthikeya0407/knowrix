"""Database outages become a clean 503, without leaking connection details."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError


def _add_failing_route(app: FastAPI, error: Exception) -> None:
    async def fail() -> None:
        raise error

    app.add_api_route("/fail", fail)


def test_lost_database_connection_returns_503(app: FastAPI) -> None:
    secret_detail = "connection to server at 10.0.0.5 failed"
    _add_failing_route(app, OperationalError("SELECT 1", {}, Exception(secret_detail)))

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/fail")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert secret_detail not in response.text


def test_full_connection_pool_returns_503(app: FastAPI) -> None:
    _add_failing_route(app, PoolTimeoutError("QueuePool limit reached"))

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/fail")

    assert response.status_code == 503
    assert "QueuePool" not in response.text
