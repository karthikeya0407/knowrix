"""Question vectors (TD-087). The same question with the same model always gives the same
vector, so a vector can be kept for days and never needs invalidating: the key holds the
model's name, its exact version (files revision) and the query prefix.

Only questions are cached (documents are embedded once, in the worker). Values are float32
bytes, not pickles: nothing read from Redis is ever executed.
"""

import array
import hashlib
from collections.abc import Sequence

from app.cache.store import Cache
from app.embeddings.base import EmbeddingModel, EmbeddingSpec

KIND = "query_embedding"


class CachingEmbedder:
    """An embedding model whose `embed_query` looks in the cache first. Everything else is the
    model's own."""

    def __init__(self, model: EmbeddingModel, cache: Cache, ttl_seconds: float) -> None:
        self.model = model
        self.cache = cache
        self.ttl_seconds = ttl_seconds

    def __getattr__(self, name: str):
        return getattr(self.model, name)

    @property
    def name(self) -> str:
        return self.model.name

    @property
    def dimensions(self) -> int:
        return self.model.dimensions

    @property
    def max_tokens(self) -> int:
        return self.model.max_tokens

    def spec(self) -> EmbeddingSpec:
        return self.model.spec()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self.model.embed_documents(texts)

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return self.model.count_tokens(texts)

    def embed_query(self, text: str) -> list[float]:
        spec = self.model.spec()
        prefix = getattr(self.model, "query_prefix", "")
        digest = hashlib.sha256(f"{prefix}\x00{text}".encode()).hexdigest()
        key = f"qemb:{spec.name}:{spec.version}:{spec.dimensions}:{digest}"
        cached = self.cache.get_sync(key)
        if cached is not None and len(cached) == 4 * spec.dimensions:
            self.cache.stats.record(KIND, True)
            return array.array("f", cached).tolist()
        self.cache.stats.record(KIND, False)
        vector = self.model.embed_query(text)
        self.cache.set_sync(key, array.array("f", vector).tobytes(), self.ttl_seconds)
        return vector
