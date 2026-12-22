"""Setup for tests that use the real PostgreSQL from docker-compose.yml.

They use a separate database, `knowrix_test`, which is rebuilt from the Alembic
migrations at the start of every test run, so development data is never touched.
If PostgreSQL is not reachable, these tests are skipped and the fast tests still run.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.db.postgres import build_database_url

# Dropped and created again by every run. Runs at the same time each need their own:
# KNOWRIX_TEST_DATABASE_SUFFIX=_b gives knowrix_test_b (always a knowrix_test* name, so a wrong
# value can never drop another database).
TEST_DATABASE_NAME = "knowrix_test" + os.environ.get("KNOWRIX_TEST_DATABASE_SUFFIX", "")


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, Any]]:
    """Run async tests on asyncio. Async psycopg needs the selector event loop on Windows."""
    return "asyncio", {"loop_factory": asyncio.SelectorEventLoop}


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """The connection details from .env (or KNOWRIX_* variables), but the test database."""
    return Settings(
        environment="test",
        log_level="WARNING",
        log_format="console",
        database_name=TEST_DATABASE_NAME,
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


@pytest.fixture(scope="session")
def alembic_test_config() -> Config:
    """Alembic settings without alembic.ini, so Alembic does not reset the test logging."""
    config = Config()
    config.set_main_option("script_location", "alembic")
    return config


@pytest.fixture(scope="session")
def migrated_database(test_settings: Settings, alembic_test_config: Config) -> Iterator[None]:
    """Create an empty knowrix_test database and build every table with our migrations."""
    name = sql.Identifier(TEST_DATABASE_NAME)
    try:
        admin = psycopg.connect(
            host=test_settings.database_host,
            port=test_settings.database_port,
            user=test_settings.database_user,
            password=test_settings.database_password.get_secret_value(),
            dbname="postgres",
            autocommit=True,
            connect_timeout=3,
        )
    except psycopg.OperationalError:
        # In CI a missing database must fail the run, not quietly skip half the tests.
        if os.environ.get("KNOWRIX_REQUIRE_DATABASE"):
            raise
        pytest.skip("PostgreSQL is not reachable: run `docker compose up -d` first")

    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
        with pytest.MonkeyPatch.context() as env:
            # env.py reads its connection details from the settings, so point them at the test DB.
            env.setenv("KNOWRIX_DATABASE_NAME", TEST_DATABASE_NAME)
            command.upgrade(alembic_test_config, "head")
        yield
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))


@pytest.fixture
async def session(migrated_database: None, test_settings: Settings) -> AsyncIterator[AsyncSession]:
    """A session whose changes are all undone after the test, so tests never affect each other."""
    engine = create_async_engine(build_database_url(test_settings), poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        # Commits inside the test only end a savepoint; the outer transaction is rolled back.
        test_session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield test_session
        finally:
            await test_session.close()
            await transaction.rollback()
    await engine.dispose()
