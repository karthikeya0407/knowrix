"""Application configuration, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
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

    # Authentication. The secret key signs access tokens: anyone who knows it can create valid
    # tokens, so it lives only in .env (or a real secret store) and must be long and random.
    jwt_secret_key: SecretStr = SecretStr("")
    jwt_algorithm: Literal["HS256"] = "HS256"
    # Access tokens are short-lived; refresh tokens last longer and can be revoked.
    access_token_expire_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=30)

    # Uploaded files. A relative folder is inside backend/; it is created on the first upload.
    upload_dir: Path = Path("uploads")
    # The largest file accepted, in bytes (25 MB). Bigger uploads are refused with 413.
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1, le=1024 * 1024 * 1024)

    # Ingestion (reading the text out of uploaded files). Longer documents fail with a clear
    # reason instead of keeping the server busy for minutes.
    ingestion_max_pages: int = Field(default=2000, ge=1, le=100_000)

    @field_validator("jwt_secret_key")
    @classmethod
    def _secret_key_is_long_enough(cls, value: SecretStr) -> SecretStr:
        """An empty key is allowed (tools such as Alembic need no tokens); a short one is not."""
        if 0 < len(value.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters long")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (environment variables are read only once)."""
    return Settings()
