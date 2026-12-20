"""Choosing the embedding model from the settings, so replacing it needs no code change."""

from typing import TYPE_CHECKING

from app.embeddings.base import EmbeddingModel
from app.embeddings.hashing import HashingEmbeddingModel

if TYPE_CHECKING:
    from app.core.config import Settings


def create_embedding_model(settings: "Settings") -> EmbeddingModel:
    """The configured model. Nothing is downloaded or loaded until it is first used."""
    if settings.embedding_provider == "hashing":
        return HashingEmbeddingModel()
    from app.embeddings.fastembed_model import FastEmbedModel

    return FastEmbedModel(
        settings.embedding_model,
        cache_dir=settings.embedding_cache_dir,
        batch_size=settings.embedding_batch_size,
        threads=settings.embedding_threads,
        query_prefix=settings.embedding_query_prefix,
    )
