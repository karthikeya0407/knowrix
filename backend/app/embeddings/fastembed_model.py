"""Hugging Face embedding models run by fastembed on ONNX Runtime.

Why not sentence-transformers: it needs PyTorch, and Smart App Control blocks PyTorch's core
library on the development machine (TECHNICAL_DECISIONS TD-070). ONNX Runtime runs the same
models without PyTorch, and its files are signed by Microsoft.

The model is downloaded the first time it is used (into `cache_dir`, tens to hundreds of MB)
and loaded once per process. Loading is guarded by a lock, because worker threads may ask for
it at the same moment.
"""

import os
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.embeddings.base import EmbeddingError, EmbeddingSpec

# Huggingface Hub (used by fastembed to download models) prints a warning on Windows when it
# cannot create symbolic links, and would send anonymous usage data. Neither is wanted.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def supported_models() -> dict[str, dict[str, Any]]:
    """Every model fastembed can run, by name, with its vector size. Needs no download."""
    from fastembed import TextEmbedding

    return {entry["model"]: entry for entry in TextEmbedding.list_supported_models()}


class FastEmbedModel:
    def __init__(
        self,
        model_name: str,
        cache_dir: Path,
        batch_size: int = 32,
        threads: int | None = None,
        query_prefix: str = "",
    ) -> None:
        # Nothing is imported or checked here: creating the app stays fast and works offline.
        # An unsupported name is reported on first use.
        self.name = model_name
        self.max_tokens = 512
        self._dimensions: int | None = None
        self.cache_dir = cache_dir
        self.batch_size = batch_size
        self.threads = threads
        # Text put before every search query (some models are trained with an instruction).
        self.query_prefix = query_prefix
        self._model: Any = None
        self._tokenizer: Any = None
        self._version = ""
        self._lock = threading.Lock()

    @property
    def dimensions(self) -> int:
        if self._dimensions is None:
            description = supported_models().get(self.name)
            if description is None:
                raise EmbeddingError(f"fastembed does not support the model {self.name!r}")
            self._dimensions = int(description["dim"])
        return self._dimensions

    def spec(self) -> EmbeddingSpec:
        self._load()
        return EmbeddingSpec(self.name, self._version, self.dimensions)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        model = self._load()
        if not texts:
            return []
        return [vector.tolist() for vector in model.embed(list(texts), batch_size=self.batch_size)]

    def embed_query(self, text: str) -> list[float]:
        model = self._load()
        return next(iter(model.query_embed([self.query_prefix + text]))).tolist()

    def count_tokens(self, texts: Sequence[str]) -> list[int]:
        self._load()
        return [len(encoding.ids) for encoding in self._tokenizer.encode_batch(list(texts))]

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                self._model = self._open()
        return self._model

    def _open(self) -> Any:
        from fastembed import TextEmbedding
        from tokenizers import Tokenizer

        dimensions = self.dimensions  # raises EmbeddingError for an unsupported model
        try:
            model = TextEmbedding(self.name, cache_dir=str(self.cache_dir), threads=self.threads)
            inner = model.model
            model_dir = Path(inner._model_dir)
            # The model's own limit (its tokenizer cuts longer input off at this length).
            self.max_tokens = int(inner.tokenizer.truncation["max_length"])
            # A second copy of the tokenizer that does not cut anything off, to measure how
            # long texts really are (and so how many get cut off).
            tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
            tokenizer.no_truncation()
            tokenizer.no_padding()
        except Exception as exc:
            # Usually no network for the first download, or a damaged download.
            raise EmbeddingError(
                f"could not load the embedding model {self.name!r}: {type(exc).__name__}"
            ) from exc
        if model.embedding_size != dimensions:
            raise EmbeddingError(f"{self.name!r} makes vectors of an unexpected size")
        self._tokenizer = tokenizer
        # A Hugging Face snapshot folder is named after the exact revision it contains.
        self._version = model_dir.name
        return model
