"""Application configuration, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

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

    @field_validator("jwt_secret_key")
    @classmethod
    def _secret_key_is_long_enough(cls, value: SecretStr) -> SecretStr:
        """An empty key is allowed (tools such as Alembic need no tokens); a short one is not."""
        if 0 < len(value.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters long")
        return value

    @model_validator(mode="after")
    def _overlap_is_smaller_than_a_chunk(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be smaller than chunk_size_tokens")
        return self

    def chunking_config(self) -> ChunkingConfig:
        return ChunkingConfig(
            strategy=self.chunking_strategy,
            chunk_size_tokens=self.chunk_size_tokens,
            chunk_overlap_tokens=self.chunk_overlap_tokens,
            metadata_aware=self.chunking_metadata_aware,
        )


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (environment variables are read only once)."""
    return Settings()
