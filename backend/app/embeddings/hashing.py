"""A tiny embedding model for tests and offline development: no download, always the same
vectors. It only notices shared words, so it is no substitute for a real model in search."""

import zlib
from collections.abc import Sequence

from app.chunking.embeddings import HashingEmbedder
from app.chunking.tokens import ApproximateTokenCounter
from app.embeddings.base import EmbeddingSpec


class HashingEmbeddingModel:
    def __init__(self, dimensions: int = 256, name: str = "hashing-v1", version: str = "1") -> None:
        self.name = name
        self.version = version
        self.dimensions = dimensions
        self.max_tokens = 100_000
        self._embedder = HashingEmbedder(dimensions)
        self._counter = ApproximateTokenCounter()

    def spec(self) -> EmbeddingSpec:
        return EmbeddingSpec(self.name, self.version, self.dimensions)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [
            self._never_zero(text, vector)
            for text, vector in zip(texts, self._embedder.embed(list(texts)), strict=True)
        ]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def _never_zero(self, text: str, vector: list[float]) -> list[float]:
        """Text with only very common words (or none) gets no counts at all. A vector of zeros
        cannot be stored, so such text points in one direction chosen by its hash instead."""
        if any(vector):
            return vector
        fallback = [0.0] * self.dimensions
        fallback[zlib.crc32(text.encode("utf-8")) % self.dimensions] = 1.0
        return fallback

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return [self._counter.count(text) for text in texts]
