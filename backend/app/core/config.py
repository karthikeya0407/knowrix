"""Application configuration, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime settings for Knowrix.

    Every value can be overridden by an environment variable with the KNOWRIX_ prefix,
    for example KNOWRIX_LOG_LEVEL=DEBUG. Real environment variables take priority over .env.
    """

    model_config = SettingsConfigDict(
        env_prefix="KNOWRIX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Knowrix"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False

    api_v1_prefix: str = "/api/v1"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    # Browser origins allowed to call the API (the React dev server runs on port 5173).
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Database (PostgreSQL). The password is a SecretStr, so it shows as ********** if printed.
    database_host: str = "127.0.0.1"
    database_port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = "knowrix"
    database_user: str = "knowrix"
    database_password: SecretStr = SecretStr("")
    # Connection pool: connections kept open and reused, plus extra ones allowed under load.
    database_pool_size: int = Field(default=5, ge=1)
    database_max_overflow: int = Field(default=10, ge=0)
    # Seconds to wait for a free connection before giving up.
    database_pool_timeout: float = Field(default=30.0, gt=0)
    # Log every SQL statement (useful for learning; keep off in production).
    database_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (environment variables are read only once)."""
    return Settings()
