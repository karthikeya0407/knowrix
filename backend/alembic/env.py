"""Alembic runs this file for every command. It connects Alembic to our settings and models."""

import asyncio
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.db.postgres import build_database_url
from app.models import Base  # importing app.models registers all 13 tables

config = context.config

# Set up Alembic's own console logging from alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The tables Alembic compares against the database when you use --autogenerate.
target_metadata = Base.metadata

# Vector indexes (one per embedding model) are partial expression indexes that SQLAlchemy
# models cannot describe. They are written by hand in migrations (app/embeddings/indexing.py),
# so autogenerate must not offer to drop them.
VECTOR_INDEX_PREFIX = "ix_embeddings_hnsw_"


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    return not (type_ == "index" and reflected and (name or "").startswith(VECTOR_INDEX_PREFIX))


# The connection address comes from our settings (.env), never from alembic.ini,
# so the password is stored in only one place.
database_url = build_database_url(Settings())


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (alembic upgrade --sql). No connection is made."""
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        include_object=include_object,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, include_object=include_object
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Open one connection, run the migrations, then close it."""
    # NullPool: no pool needed, Alembic uses a single connection and then exits.
    engine = create_async_engine(database_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    """Connect to the database and apply the migrations."""
    if sys.platform == "win32":
        # Async psycopg does not work with Windows' default event loop (Proactor).
        asyncio.run(run_async_migrations(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
