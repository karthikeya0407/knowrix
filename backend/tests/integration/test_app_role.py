"""The least-privilege database role (Phase 20, TD-092): rows yes, schema no."""

import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import errors, sql

from app.core.config import Settings
from app.db.app_role import ensure_app_role

pytestmark = pytest.mark.integration


def _connect(settings: Settings, user: str, password: str) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.database_host,
        port=settings.database_port,
        user=user,
        password=password,
        dbname=settings.database_name,
        autocommit=True,
        connect_timeout=5,
    )


@pytest.fixture
def app_role(migrated_database: None, test_settings: Settings) -> Iterator[tuple[str, str]]:
    role = f"knowrix_app_t{uuid.uuid4().hex[:8]}"
    password = uuid.uuid4().hex
    owner = test_settings.database_user
    with _connect(test_settings, owner, test_settings.database_password.get_secret_value()) as db:
        ensure_app_role(db, role, password, owner, test_settings.database_name)
        # Running it again (every deployment does) changes nothing and does not fail.
        ensure_app_role(db, role, password, owner, test_settings.database_name)
        try:
            yield role, password
        finally:
            db.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


def test_the_app_role_reads_and_changes_rows(test_settings: Settings, app_role) -> None:
    role, password = app_role
    with _connect(test_settings, role, password) as db:
        assert db.execute("SELECT count(*) FROM users").fetchone() is not None
        db.execute("UPDATE users SET email = email WHERE false")
        db.execute("DELETE FROM processing_jobs WHERE false")
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruder (id int)",
        "DROP TABLE users",
        "ALTER TABLE users ADD COLUMN intruder int",
        "TRUNCATE chunks",
        "UPDATE alembic_version SET version_num = 'x'",
        "CREATE ROLE intruder",
    ],
)
def test_the_app_role_cannot_change_the_schema(
    test_settings: Settings, app_role, statement: str
) -> None:
    role, password = app_role
    with _connect(test_settings, role, password) as db, pytest.raises(errors.InsufficientPrivilege):
        db.execute(statement)


def test_tables_from_later_migrations_are_granted_too(test_settings: Settings, app_role) -> None:
    role, password = app_role
    owner = test_settings.database_user
    with _connect(test_settings, owner, test_settings.database_password.get_secret_value()) as db:
        db.execute("CREATE TABLE later_migration (id int)")
        try:
            with _connect(test_settings, role, password) as app:
                app.execute("INSERT INTO later_migration VALUES (1)")
                assert app.execute("SELECT count(*) FROM later_migration").fetchone() == (1,)
        finally:
            db.execute("DROP TABLE later_migration")


def test_a_short_password_is_refused(test_settings: Settings, migrated_database: None) -> None:
    owner = test_settings.database_user
    with (
        _connect(test_settings, owner, test_settings.database_password.get_secret_value()) as db,
        pytest.raises(ValueError, match="16 characters"),
    ):
        ensure_app_role(db, "knowrix_app_short", "short", owner, test_settings.database_name)
