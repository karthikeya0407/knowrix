"""Application configuration, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.chunking.config import (
    DEFAULT_CHUNK_OVERLAP_TOKENS,
    DEFAULT_CHUNK_SIZE_TOKENS,
    DEFAULT_METADATA_AWARE,
    DEFAULT_STRATEGY,
    MAX_CHUNK_SIZE_TOKENS,
    MIN_CHUNK_SIZE_TOKENS,
    ChunkingConfig,
    ChunkingStrategy,
)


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
    # Give up opening a connection after this many seconds, and stop any single SQL statement
    # after this many (Phase 18): an unreachable database answered 503 only after about two
    # minutes without a connect timeout.
    database_connect_timeout_seconds: int = Field(default=5, ge=1, le=120)
    database_statement_timeout_seconds: int = Field(default=60, ge=1, le=3600)
    # Encryption of the database connection (Phase 20). "prefer" uses TLS when the server offers
    # it; use "verify-full" (with KNOWRIX_DATABASE_SSL_ROOT_CERT) for a hosted database reached
    # over a network. The Compose stack's database is on an internal Docker network.
    database_ssl_mode: Literal[
        "disable", "allow", "prefer", "require", "verify-ca", "verify-full"
    ] = "prefer"
    database_ssl_root_cert: Path | None = None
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

    # Chunking (splitting each version's text into pieces for search). Sizes are in tokens.
    # Changing these affects documents processed afterwards; process older ones again.
    chunking_strategy: ChunkingStrategy = DEFAULT_STRATEGY
    chunk_size_tokens: int = Field(
        default=DEFAULT_CHUNK_SIZE_TOKENS, ge=MIN_CHUNK_SIZE_TOKENS, le=MAX_CHUNK_SIZE_TOKENS
    )
    chunk_overlap_tokens: int = Field(default=DEFAULT_CHUNK_OVERLAP_TOKENS, ge=0)
    chunking_metadata_aware: bool = DEFAULT_METADATA_AWARE

    # Embeddings (one vector per chunk, for semantic search). "fastembed" runs a Hugging Face
    # model on ONNX Runtime; "hashing" is a stand-in that needs no download (tests only).
    # Changing the model affects documents processed afterwards: run the backfill
    # (`uv run python -m app.embeddings.backfill`) to embed older ones with the new model.
    embedding_provider: Literal["fastembed", "hashing"] = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # How many chunks go through the model at once (more = faster, but more memory).
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    # Where downloaded models are kept. A relative folder is inside backend/ (ignored by Git).
    embedding_cache_dir: Path = Path(".models")
    # CPU threads for the model; empty = let ONNX Runtime decide.
    embedding_threads: int | None = Field(default=None, ge=1, le=64)
    # Text put before every search query before it is embedded (documents never get it).
    # BGE models were trained with "Represent this sentence for searching relevant passages: ".
    embedding_query_prefix: str = Field(default="", max_length=200)

    # Search (dense and keyword retrieval).
    search_default_top_k: int = Field(default=10, ge=1, le=50)
    # HNSW candidate list size for searches; empty = pgvector's default (40).
    search_hnsw_ef_search: int | None = Field(default=None, ge=1, le=1000)
    # Keyword search ranking (BM25, TD-079): k1 = how quickly repeating a word stops adding
    # to the score; b = how much longer chunks are held back (0 = not at all, 1 = fully).
    search_bm25_k1: float = Field(default=1.2, gt=0, le=10)
    search_bm25_b: float = Field(default=0.75, ge=0, le=1)
    # Hybrid search (TD-081): how dense and sparse results are fused, and how many each
    # retriever contributes. RRF k = 60 and 20 candidates each won EXP-B-1 / EXP-G-1.
    search_hybrid_method: Literal["rrf", "weighted"] = "rrf"
    search_rrf_k: int = Field(default=60, ge=0, le=1000)
    search_hybrid_candidates: int = Field(default=20, ge=1, le=50)
    search_hybrid_dense_weight: float = Field(default=1.0, ge=0, le=10)
    search_hybrid_sparse_weight: float = Field(default=1.0, ge=0, le=10)
    # Reranking (POST /search/retrieve, TD-082): a cross-encoder re-scores the best hybrid
    # candidates. "word-overlap" is a stand-in for tests (no download).
    rerank_enabled: bool = True
    rerank_provider: Literal["fastembed", "word-overlap"] = "fastembed"
    rerank_model: str = Field(default="knowrix/ms-marco-MiniLM-L-6-v2-int8", max_length=200)
    # How many fused candidates are reranked (about 40 ms each on the development laptop;
    # 10 kept nearly all of the gain of 20 at half the time, EXP-H-1).
    rerank_candidates: int = Field(default=10, ge=1, le=50)
    # Question + chunk tokens the model reads; longer pairs lose the end of the chunk.
    rerank_max_tokens: int = Field(default=512, ge=32, le=512)
    rerank_threads: int | None = Field(default=None, ge=1, le=64)

    # Answers (Phase 12, TD-083). "anthropic" calls Claude through the official SDK; "fake" is a
    # deterministic stand-in for tests and for development without a key (no network).
    llm_provider: Literal["anthropic", "fake"] = "anthropic"
    llm_model: str = Field(default="claude-opus-5-5", max_length=100)
    # How much the model thinks before answering: low, medium, high, xhigh, max. Claude Opus
    # 5.5 always thinks; effort is the control (its own default is medium).
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # Upper limit on one answer's length in tokens (a cap, not a target).
    llm_max_tokens: int = Field(default=16000, ge=256, le=64000)
    llm_timeout_seconds: float = Field(default=120.0, ge=5, le=600)
    # The SDK retries connection errors, 408/409/429 and 5xx this many times, with backoff.
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    # If Claude's safety filters decline, let the API retry on a fallback model chosen for
    # the refusal category (server-side fallbacks). Answers say which model served them.
    llm_refusal_fallback: bool = True
    # Optional. Empty: the SDK finds credentials itself (ANTHROPIC_API_KEY or `ant auth
    # login`). Never commit a real key; .env is ignored by Git.
    anthropic_api_key: SecretStr = SecretStr("")
    # US dollars per million tokens, used to record what each answer cost. From Anthropic's
    # price list as cached on 2026-11-03; update when prices change.
    llm_prices: dict[str, dict[str, float]] = Field(
        default_factory=lambda: {
            "claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.2},
            "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.1},
            "claude-haiku-5-5": {"input": 0.1, "output": 0.5},
        }
    )
    # Context for answers: how many reranked chunks are considered, and how many tokens of
    # them at most go to the model (approximate count, TD-063).
    chat_retrieval_top_k: int = Field(default=8, ge=1, le=20)
    chat_context_tokens: int = Field(default=3000, ge=200, le=50000)
    # Earlier question-answer pairs sent with a follow-up question.
    chat_history_turns: int = Field(default=3, ge=0, le=10)

    # Evidence checks and abstention (Phase 13, TD-084). Cut-offs on the reranking model's
    # score of the best chunk, per model (the scale is the model's own): below
    # `abstain_below` the model is not asked; below `weak_below` the evidence is weak, and a
    # question word that no document mentions also stops the answer. Measured on 70
    # answerable and 30 unanswerable questions (EXPERIMENT_LOG EXP-J-1). A model without an
    # entry is not used to withhold answers ("unmeasured").
    evidence_abstention_enabled: bool = True
    evidence_thresholds: dict[str, dict[str, float]] = Field(
        default_factory=lambda: {
            "knowrix/ms-marco-MiniLM-L-6-v2-int8": {"abstain_below": -4.0, "weak_below": -1.0},
        }
    )
    # An answer none of whose citations could be checked is replaced by "I could not find an
    # answer" (the draft stays in the message's metadata).
    chat_withhold_uncited: bool = True
    # Sources whose newest version is older than this are marked as possibly out of date.
    chat_stale_after_days: int = Field(default=365, ge=1, le=36500)

    # Evaluation (Phase 14, TD-085). The judge scores faithfulness, answer relevance and
    # citation support; it uses the provider above ("fake": a word-overlap stand-in).
    evaluation_judge_model: str = Field(default="claude-opus-5-5", max_length=100)
    evaluation_judge_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # The most one run may be allowed to spend, in US dollars. Each run that uses a paid model
    # must also state its own limit, at most this.
    evaluation_max_cost_usd: float = Field(default=5.0, gt=0, le=1000)
    # Questions answered at the same time when a real model is used.
    evaluation_concurrency: int = Field(default=4, ge=1, le=16)
    # The code's commit, stored with every run. Empty: read from the Git folder, if any.
    git_commit: str = Field(default="", max_length=40)

    # Background jobs (Phase 15, TD-086). "celery": processing and evaluation runs go to a
    # Redis queue and a separate worker process (`python -m celery -A app.worker worker`);
    # "inline": they run inside the API process after the response (tests, quick trials).
    task_backend: Literal["celery", "inline"] = "celery"
    # Redis (docker-compose.yml): the queue. The password lives only in .env.
    redis_host: str = "127.0.0.1"
    redis_port: int = Field(default=6379, ge=1, le=65535)
    redis_db: int = Field(default=0, ge=0, le=15)
    redis_password: SecretStr = SecretStr("")
    # A job that fails for a temporary reason (database, model, unexpected error) is tried
    # this many times in all, waiting base × 4^(try − 1) seconds before each new try (30 s,
    # 2 min, ...). A file that cannot be read fails at once. Then it is "dead-lettered".
    job_max_attempts: int = Field(default=3, ge=1, le=10)
    job_retry_base_seconds: float = Field(default=30.0, ge=0, le=3600)
    # A running job writes a heartbeat this often; one silent for `job_lease_seconds` is
    # taken as abandoned (its worker stopped) and tried again.
    job_heartbeat_seconds: float = Field(default=15.0, gt=0, le=300)
    job_lease_seconds: float = Field(default=120.0, gt=0, le=3600)
    # A document job (reading, chunking, embedding) that runs longer than this is stopped and
    # marked failed (Phase 20, KI-032): a pathological file cannot keep a job running forever.
    # Python cannot stop the parsing thread itself; it finishes and its result is discarded.
    job_time_limit_seconds: float = Field(default=900.0, ge=1, le=86400)
    # A job still queued this long after it was sent is sent again (the message may be lost).
    job_resend_after_seconds: float = Field(default=600.0, gt=0, le=86400)
    # How often a worker looks for abandoned or lost jobs.
    job_sweep_seconds: float = Field(default=60.0, gt=0, le=3600)
    # Jobs one worker process runs at the same time.
    worker_concurrency: int = Field(default=2, ge=1, le=16)
    # Workers tidy up this often: refresh tokens expired over a day ago (KI-018), and stored
    # files no document version points to and older than `cleanup_file_age_seconds` (KI-021).
    cleanup_enabled: bool = True
    cleanup_seconds: float = Field(default=3600.0, gt=0, le=86400)
    cleanup_file_age_seconds: float = Field(default=86400.0, ge=3600, le=30 * 86400)

    # Caching (Phase 16, TD-087), in Redis ("memory": this process only; "none": off).
    cache_backend: Literal["redis", "memory", "none"] = "redis"
    # Question vectors never go stale (the key holds the model version): keep them a week.
    cache_query_embedding_ttl_seconds: float = Field(default=7 * 86400, gt=0, le=30 * 86400)
    # Search results: invalidated by any change to the searched documents; expire anyway.
    cache_retrieval_ttl_seconds: float = Field(default=600.0, gt=0, le=86400)
    # Answers to exactly the same request (question, passages, history, settings).
    cache_answers_enabled: bool = True
    cache_answer_ttl_seconds: float = Field(default=3600.0, gt=0, le=7 * 86400)

    # Limits per user (Phase 16): the total size of all their stored files (every version),
    # and what their answers may cost per day (UTC), in US dollars. 0 = no limit.
    storage_quota_bytes: int = Field(default=1024**3, ge=0)
    # Invite-only sign-up: when set, creating an account needs this code (share it with the
    # people you choose). Empty: anyone may sign up.
    registration_invite_code: SecretStr = SecretStr("")
    chat_daily_spend_limit_usd: float = Field(default=5.0, ge=0, le=10000)
    # Limits for the whole server, so many accounts cannot multiply the per-user ones (one
    # invite code makes any number of accounts): how many accounts may exist, what everyone's
    # answers together may cost per day (UTC), and the size of everyone's stored files
    # together. 0 = no limit.
    registration_max_users: int = Field(default=0, ge=0)
    # Answers one user may have being written at the same time. The spending limit is checked
    # before an answer starts, so this bounds how far parallel questions can pass it. 2 lets a
    # question asked again right after Stop through. 0 = no limit.
    chat_max_concurrent_per_user: int = Field(default=2, ge=0, le=20)
    chat_total_daily_spend_limit_usd: float = Field(default=0.0, ge=0, le=100000)
    storage_total_quota_bytes: int = Field(default=0, ge=0)

    # Observability (Phase 17, TD-089). Traces: "otlp" sends them to an OpenTelemetry
    # collector such as Jaeger (docker compose --profile observability), "console" prints them,
    # "none" records nothing. Metrics are always served at /metrics; with an OTLP endpoint
    # (Prometheus's receiver) they are also pushed every `metrics_export_seconds`.
    tracing_exporter: Literal["otlp", "console", "none"] = "none"
    otlp_traces_endpoint: str = "http://127.0.0.1:4318/v1/traces"
    metrics_endpoint_enabled: bool = True
    metrics_otlp_endpoint: str = ""
    metrics_export_seconds: float = Field(default=15.0, ge=1, le=300)
    # When set, GET /metrics needs `Authorization: Bearer <token>`.
    metrics_token: SecretStr = SecretStr("")
    # How often the API checks its dependencies, queue and dead letters for the metrics.
    health_monitor_seconds: float = Field(default=30.0, ge=5, le=3600)

    # Rate limits (Phase 16, TD-088): "<count>/<second|minute|hour|day>" per group. Auth
    # (registration, login) and session (refreshing a session) are counted per client address,
    # the others per user. Remove a group to lift its limit. Refreshing has its own, looser
    # limit (Frontend Phase 6): the browser app refreshes on every page load and in every tab,
    # and a refresh token (43 random characters) cannot be guessed.
    rate_limit_enabled: bool = True
    rate_limits: dict[str, str] = Field(
        default_factory=lambda: {
            # Per address. Many visitors can share one address behind a proxy (Vercel), so
            # this is a ceiling against floods; `login_failures` stops password guessing.
            "auth": "30/minute",
            # Wrong passwords per account, from any address.
            "login_failures": "10/hour",
            "session": "60/minute",
            "upload": "30/minute",
            "search": "120/minute",
            "chat": "20/minute",
            "preview": "20/minute",
            "evaluation": "10/minute",
        }
    )

    @field_validator("jwt_secret_key")
    @classmethod
    def _secret_key_is_long_enough(cls, value: SecretStr) -> SecretStr:
        """An empty key is allowed (tools such as Alembic need no tokens); a short one is not."""
        if 0 < len(value.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters long")
        return value

    @field_validator("rate_limits")
    @classmethod
    def _rate_limits_are_valid(cls, value: dict[str, str]) -> dict[str, str]:
        from app.core.ratelimit import parse_rule

        for rule in value.values():
            parse_rule(rule)
        return value

    @model_validator(mode="after")
    def _a_lease_outlasts_heartbeats(self) -> "Settings":
        if self.job_lease_seconds < 2 * self.job_heartbeat_seconds:
            raise ValueError("job_lease_seconds must be at least twice job_heartbeat_seconds")
        return self

    @model_validator(mode="after")
    def _overlap_is_smaller_than_a_chunk(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be smaller than chunk_size_tokens")
        return self

    @model_validator(mode="after")
    def _evidence_thresholds_are_ordered(self) -> "Settings":
        for model, values in self.evidence_thresholds.items():
            if set(values) != {"abstain_below", "weak_below"}:
                raise ValueError(
                    f"evidence_thresholds[{model!r}] needs exactly abstain_below and weak_below"
                )
            if values["weak_below"] < values["abstain_below"]:
                raise ValueError(f"evidence_thresholds[{model!r}]: weak_below < abstain_below")
        return self

    @model_validator(mode="after")
    def _production_is_safe(self) -> "Settings":
        """Production refuses settings meant for development and tests (Phase 20, TD-092): the
        process stops at startup with every problem listed instead of running unsafely."""
        if self.environment != "production":
            return self
        problems = production_problems(self)
        if problems:
            raise ValueError("unsafe for production: " + "; ".join(problems))
        return self

    def redis_url(self) -> str:
        """The Redis address with its password (never log it)."""
        password = quote(self.redis_password.get_secret_value(), safe="")
        auth = f":{password}@" if password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    def chunking_config(self) -> ChunkingConfig:
        return ChunkingConfig(
            strategy=self.chunking_strategy,
            chunk_size_tokens=self.chunk_size_tokens,
            chunk_overlap_tokens=self.chunk_overlap_tokens,
            metadata_aware=self.chunking_metadata_aware,
        )


def production_problems(settings: Settings) -> list[str]:
    """Settings that are fine on a laptop or in tests but unsafe in production."""
    checks = [
        (settings.debug, "KNOWRIX_DEBUG must be false"),
        (settings.database_echo, "KNOWRIX_DATABASE_ECHO must be false (it logs every query)"),
        (not settings.jwt_secret_key.get_secret_value(), "KNOWRIX_JWT_SECRET_KEY is not set"),
        (not settings.database_password.get_secret_value(), "KNOWRIX_DATABASE_PASSWORD is not set"),
        (not settings.redis_password.get_secret_value(), "KNOWRIX_REDIS_PASSWORD is not set"),
        (settings.task_backend != "celery", "KNOWRIX_TASK_BACKEND must be celery (a worker)"),
        (
            settings.cache_backend != "redis",
            "KNOWRIX_CACHE_BACKEND must be redis (rate limits shared by every process)",
        ),
        (not settings.rate_limit_enabled, "KNOWRIX_RATE_LIMIT_ENABLED must be true"),
        (settings.embedding_provider == "hashing", "KNOWRIX_EMBEDDING_PROVIDER is a test stand-in"),
        (
            settings.rerank_enabled and settings.rerank_provider == "word-overlap",
            "KNOWRIX_RERANK_PROVIDER is a test stand-in",
        ),
        (settings.llm_provider == "fake", "KNOWRIX_LLM_PROVIDER is a test stand-in"),
        ("*" in settings.cors_origins, "KNOWRIX_CORS_ORIGINS must not contain *"),
        (settings.log_format != "json", "KNOWRIX_LOG_FORMAT must be json"),
        (
            settings.metrics_endpoint_enabled and not settings.metrics_token.get_secret_value(),
            "set KNOWRIX_METRICS_TOKEN or KNOWRIX_METRICS_ENDPOINT_ENABLED=false "
            "(/metrics would be public)",
        ),
    ]
    return [message for failed, message in checks if failed]


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (environment variables are read only once)."""
    return Settings()
