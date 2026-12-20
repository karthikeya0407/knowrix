"""What an embedding model must offer, whichever library runs it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol


class EmbeddingError(Exception):
    """The model could not be loaded or gave vectors that cannot be stored.

    The message is for logs and developers. It never contains document text.
    """


@dataclass(frozen=True)
class EmbeddingSpec:
    """Which model made a vector. Vectors are only comparable with the same spec.

    `version` pins the exact model files (for Hugging Face models: the revision of the
    downloaded snapshot), so a silently updated model is noticed as a new version.
    """

    name: str
    version: str
    dimensions: int

    def describe(self) -> dict[str, Any]:
        return {"model": self.name, "version": self.version, "dimensions": self.dimensions}


class EmbeddingModel(Protocol):
    """An embedding model. Methods are synchronous (CPU work): call them from a worker thread.

    `name` and `dimensions` are known without loading the model; `spec()` may load it.
    """

    name: str
    dimensions: int
    # The longest input in the model's own tokens; longer texts are cut off by the model.
    max_tokens: int

    def spec(self) -> EmbeddingSpec: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in the same order."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """A vector for a search question (some models treat questions differently)."""
        ...

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        """Each text's length in the model's own tokens, without cutting anything off."""
        ...


class ChunkingEmbedder:
    """Lets the semantic chunking strategy use a real embedding model (its `Embedder`)."""

    def __init__(self, model: EmbeddingModel) -> None:
        self.model = model
        self.name = model.name

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self.model.embed_documents(texts)
