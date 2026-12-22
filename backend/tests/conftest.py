"""Shared test setup. pytest loads this file automatically before running any test."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from tests.fakes import FakeDatabase


@pytest.fixture
def settings() -> Settings:
    """Fixed settings for tests, so a developer's own .env file can never change the results."""
    return Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        log_format="console",
        jwt_secret_key="test-secret-key-only-for-automated-tests",
        # No model download in tests: the stand-in model gives the same vectors every time.
        embedding_provider="hashing",
        # No reranking model download either: a word-overlap stand-in.
        rerank_provider="word-overlap",
        # No language model calls in tests: a deterministic stand-in.
        llm_provider="fake",
        # Background jobs run inside the test app, not in a Celery worker.
        task_backend="inline",
        # No shared cache and no rate limits, unless a test asks for them.
        cache_backend="none",
        rate_limit_enabled=False,
    )


@pytest.fixture
def database() -> FakeDatabase:
    """A fresh fake database for every test. A test can change it, e.g. make ping() fail."""
    return FakeDatabase()


@pytest.fixture
def app(settings: Settings, database: FakeDatabase) -> FastAPI:
    """A fresh app for every test, so one test can never affect another."""
    application = create_app(settings, database=database)
    # Endpoints that ask for get_settings() receive the test settings instead.
    application.dependency_overrides[get_settings] = lambda: settings
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A fake browser that calls the app directly, without starting a real server."""
    # `with` also runs the app's startup and shutdown code (the lifespan).
    with TestClient(app) as test_client:
        yield test_client
