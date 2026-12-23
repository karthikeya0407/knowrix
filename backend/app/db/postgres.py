"""PostgreSQL connection: one async engine (with a connection pool) and a session factory."""

from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def build_database_url(settings: Settings) -> URL:
    """Build the connection address. URL.create safely escapes special characters."""
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.database_user,
        password=settings.database_password.get_secret_value(),
        host=settings.database_host,
        port=settings.database_port,
        database=settings.database_name,
        # In the address, so the app, Alembic and every tool connect the same way (Phase 20).
        query=ssl_options(settings),
    )


def ssl_options(settings: Settings) -> dict[str, str]:
    """libpq's TLS options for the configured mode."""
    options = {"sslmode": settings.database_ssl_mode}
    if settings.database_ssl_root_cert:
        options["sslrootcert"] = str(settings.database_ssl_root_cert)
    return options


class PostgresDatabase:
    """The real database. It follows the Database Protocol from app/db/interface.py."""

    def __init__(self, settings: Settings) -> None:
        # Creating the engine does not connect yet: connections open on first use.
        self.engine: AsyncEngine = create_async_engine(
            build_database_url(settings),
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_timeout=settings.database_pool_timeout,
            # Test each pooled connection before reuse, so a restarted database
            # does not cause errors on the first requests afterwards.
            pool_pre_ping=True,
            # Keep query values (emails, document text, ...) out of error messages and logs.
            hide_parameters=True,
            # Fail fast when the database cannot be reached, and stop runaway statements.
            connect_args={
                "connect_timeout": settings.database_connect_timeout_seconds,
                "options": f"-c statement_timeout={settings.database_statement_timeout_seconds}s",
            },
            echo=settings.database_echo,
        )
        # Creates sessions: one session = one unit of work (usually one request).
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine, expire_on_commit=False
        )

    async def ping(self) -> None:
        """Run the smallest possible query; raises an exception if the database is unreachable."""
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        """Close every pooled connection. Called once at shutdown."""
        await self.engine.dispose()
