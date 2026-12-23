"""Production refuses development and test settings (Phase 20, TD-092)."""

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings, production_problems

SAFE = {
    "environment": "production",
    "jwt_secret_key": SecretStr("x" * 48),
    "database_password": SecretStr("a-database-password"),
    "redis_password": SecretStr("a-redis-password"),
    "metrics_endpoint_enabled": False,
}


def test_safe_production_settings_are_accepted() -> None:
    settings = Settings(_env_file=None, **SAFE)
    assert production_problems(settings) == []


@pytest.mark.parametrize(
    ("change", "named"),
    [
        ({"debug": True}, "KNOWRIX_DEBUG"),
        ({"database_echo": True}, "KNOWRIX_DATABASE_ECHO"),
        ({"jwt_secret_key": SecretStr("")}, "KNOWRIX_JWT_SECRET_KEY"),
        ({"database_password": SecretStr("")}, "KNOWRIX_DATABASE_PASSWORD"),
        ({"redis_password": SecretStr("")}, "KNOWRIX_REDIS_PASSWORD"),
        ({"task_backend": "inline"}, "KNOWRIX_TASK_BACKEND"),
        ({"cache_backend": "memory"}, "KNOWRIX_CACHE_BACKEND"),
        ({"rate_limit_enabled": False}, "KNOWRIX_RATE_LIMIT_ENABLED"),
        ({"embedding_provider": "hashing"}, "KNOWRIX_EMBEDDING_PROVIDER"),
        ({"rerank_provider": "word-overlap"}, "KNOWRIX_RERANK_PROVIDER"),
        ({"llm_provider": "fake"}, "KNOWRIX_LLM_PROVIDER"),
        ({"cors_origins": ["*"]}, "KNOWRIX_CORS_ORIGINS"),
        ({"log_format": "console"}, "KNOWRIX_LOG_FORMAT"),
        ({"metrics_endpoint_enabled": True}, "KNOWRIX_METRICS_TOKEN"),
    ],
)
def test_each_unsafe_setting_stops_production_startup(change: dict, named: str) -> None:
    with pytest.raises(ValidationError, match=named):
        Settings(_env_file=None, **{**SAFE, **change})


def test_metrics_with_a_token_are_allowed_in_production() -> None:
    settings = Settings(
        _env_file=None,
        **{**SAFE, "metrics_endpoint_enabled": True, "metrics_token": SecretStr("t" * 32)},
    )
    assert production_problems(settings) == []


def test_the_same_settings_are_fine_outside_production() -> None:
    settings = Settings(_env_file=None, **{**SAFE, "environment": "development", "debug": True})
    assert settings.debug


def test_problems_never_include_secret_values() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **{**SAFE, "debug": True})
    assert "a-database-password" not in str(error.value)
    assert "x" * 48 not in str(error.value)


def test_production_responses_carry_hsts_and_others_do_not() -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.fakes import FakeDatabase

    for environment, expected in (("production", True), ("development", False)):
        app = create_app(
            Settings(_env_file=None, **{**SAFE, "environment": environment}),
            database=FakeDatabase(),
        )
        response = TestClient(app).get("/api/v1/health")  # no lifespan: nothing is contacted
        assert ("Strict-Transport-Security" in response.headers) is expected, environment


def test_the_database_address_carries_the_tls_mode() -> None:
    from pathlib import Path

    from app.db.postgres import build_database_url

    settings = Settings(
        _env_file=None, database_ssl_mode="verify-full", database_ssl_root_cert=Path("ca.pem")
    )
    url = build_database_url(settings)
    assert url.query == {"sslmode": "verify-full", "sslrootcert": "ca.pem"}
    assert Settings(_env_file=None).database_ssl_mode == "prefer"
