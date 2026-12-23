"""The app's least-privilege database role (Phase 20, TD-092).

The API and the worker connect as this role: it may read and change rows, nothing more. It
cannot create, alter or drop tables, so a flaw in the app cannot change the schema or delete
a table. Only migrations use the owner account. Run after `alembic upgrade head`, as the owner
(the production `migrate` service does both):

    KNOWRIX_APP_DATABASE_PASSWORD=... python -m app.db.app_role

Safe to run on every deployment: it creates the role or updates its password and grants.
"""

import os
import sys

import psycopg
from psycopg import sql

from app.core.config import get_settings
from app.db.postgres import ssl_options

DEFAULT_ROLE = "knowrix_app"


def ensure_app_role(
    connection: psycopg.Connection, role: str, password: str, owner: str, database: str
) -> None:
    """Create or update `role` with row-level rights on every table in `public`, now and for
    tables later migrations create (as `owner`)."""
    if len(password) < 16:
        raise ValueError("the app role's password must be at least 16 characters")
    name = sql.Identifier(role)
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
    # Utility statements take no parameters: the password is quoted as a literal by psycopg.
    verb = sql.SQL("ALTER ROLE" if exists else "CREATE ROLE")
    connection.execute(
        sql.SQL(
            "{} {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}"
        ).format(verb, name, sql.Literal(password))
    )
    statements = [
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(database), name),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(name),
        sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}").format(
            name
        ),
        sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(name),
        # The migration history is the owner's to change.
        sql.SQL("REVOKE INSERT, UPDATE, DELETE ON TABLE alembic_version FROM {}").format(name),
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
        ).format(sql.Identifier(owner), name),
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
            "GRANT USAGE, SELECT ON SEQUENCES TO {}"
        ).format(sql.Identifier(owner), name),
    ]
    for statement in statements:
        connection.execute(statement)


def main() -> int:
    settings = get_settings()
    role = os.environ.get("KNOWRIX_APP_DATABASE_USER", DEFAULT_ROLE)
    password = os.environ.get("KNOWRIX_APP_DATABASE_PASSWORD", "")
    if not password:
        print("KNOWRIX_APP_DATABASE_PASSWORD is not set", file=sys.stderr)
        return 2
    with psycopg.connect(
        host=settings.database_host,
        port=settings.database_port,
        user=settings.database_user,
        password=settings.database_password.get_secret_value(),
        dbname=settings.database_name,
        connect_timeout=settings.database_connect_timeout_seconds,
        autocommit=True,
        **ssl_options(settings),
    ) as connection:
        ensure_app_role(connection, role, password, settings.database_user, settings.database_name)
    print(f"database role {role} is ready (row access only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
