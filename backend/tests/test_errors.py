"""Tests for the error format and the request ID middleware."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import NotFoundError


@pytest.fixture
def app_with_test_routes(app: FastAPI) -> FastAPI:
    """Add a few routes that exist only in tests, each triggering one kind of error."""

    @app.get("/test/not-found")
    async def raise_not_found() -> None:
        raise NotFoundError("Document not found.")

    @app.get("/test/crash")
    async def raise_unexpected() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/test/items")
    async def needs_a_number(limit: int) -> dict[str, int]:
        return {"limit": limit}

    return app


@pytest.fixture
def test_client(app_with_test_routes: FastAPI) -> TestClient:
    # raise_server_exceptions=False makes crashes return a 500 response, like a real server.
    return TestClient(app_with_test_routes, raise_server_exceptions=False)


def assert_error_shape(body: dict, code: str) -> None:
    """Every error response must have exactly these four fields."""
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "request_id", "details"}
    assert body["error"]["code"] == code
    assert body["error"]["request_id"]


def test_unknown_url_returns_404_in_standard_format(test_client: TestClient) -> None:
    response = test_client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert_error_shape(response.json(), "not_found")


def test_wrong_method_returns_405(test_client: TestClient) -> None:
    response = test_client.post("/api/v1/health")

    assert response.status_code == 405
    assert_error_shape(response.json(), "method_not_allowed")


def test_app_error_uses_its_own_status_and_message(test_client: TestClient) -> None:
    response = test_client.get("/test/not-found")

    assert response.status_code == 404
    body = response.json()
    assert_error_shape(body, "not_found")
    assert body["error"]["message"] == "Document not found."


def test_invalid_input_returns_422_without_echoing_the_input(test_client: TestClient) -> None:
    response = test_client.get("/test/items", params={"limit": "my-password-123"})

    assert response.status_code == 422
    body = response.json()
    assert_error_shape(body, "validation_error")
    assert body["error"]["details"][0]["location"] == ["query", "limit"]
    assert "my-password-123" not in response.text


def test_unexpected_crash_returns_generic_500(test_client: TestClient) -> None:
    response = test_client.get("/test/crash")

    assert response.status_code == 500
    body = response.json()
    assert_error_shape(body, "internal_error")
    assert body["error"]["message"] == "An unexpected error occurred."
    assert "secret internal detail" not in response.text
    assert "Traceback" not in response.text


def test_every_response_gets_a_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert len(response.headers["X-Request-ID"]) == 32


def test_safe_incoming_request_id_is_reused(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"


def test_unsafe_incoming_request_id_is_replaced(client: TestClient) -> None:
    unsafe = "x" * 200
    response = client.get("/api/v1/health", headers={"X-Request-ID": unsafe})

    assert response.headers["X-Request-ID"] != unsafe


def test_error_body_and_header_share_the_same_request_id(test_client: TestClient) -> None:
    response = test_client.get("/api/v1/does-not-exist")

    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
