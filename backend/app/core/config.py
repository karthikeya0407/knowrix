"""Application configuration, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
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


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (environment variables are read only once)."""
    return Settings()
