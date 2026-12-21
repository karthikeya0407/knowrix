"""Cross-encoder reranking: re-score search candidates by reading the question and each chunk
together (TD-082).

Dense search compares two separately made vectors, and keyword search counts words; a
cross-encoder reads the question and the chunk in one pass, so it judges the match more
closely, at the price of one model run per candidate. It is therefore used on the few best
candidates of hybrid search only.

Models run locally on ONNX Runtime through fastembed, like the embedding model (TD-070):
downloaded once from Hugging Face into `KNOWRIX_EMBEDDING_CACHE_DIR`, loaded on first use
behind a lock, run in a worker thread. Besides fastembed's own list, the int8-quantized ONNX
files that the Xenova repositories publish are registered here: about twice as fast on this
CPU (EXPERIMENT_LOG EXP-C-1).
"""

import threading
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from app.embeddings.base import EmbeddingError

if TYPE_CHECKING:
    from app.core.config import Settings

# Name → (Hugging Face repository, ONNX file, approximate size in GB). Apache-2.0 licensed.
QUANTIZED_MODELS = {
    "knowrix/ms-marco-MiniLM-L-6-v2-int8": (
        "Xenova/ms-marco-MiniLM-L-6-v2",
        "onnx/model_quantized.onnx",
        0.02,
    ),
    "knowrix/ms-marco-MiniLM-L-12-v2-int8": (
        "Xenova/ms-marco-MiniLM-L-12-v2",
        "onnx/model_quantized.onnx",
        0.03,
    ),
}

_registered = False
_register_lock = threading.Lock()


def register_quantized_models() -> None:
    """Make the int8 models known to fastembed (once per process)."""
    global _registered
    with _register_lock:
        if _registered:
            return
        from fastembed.common.model_description import ModelSource
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        known = {model["model"] for model in TextCrossEncoder.list_supported_models()}
        for name, (repository, model_file, size) in QUANTIZED_MODELS.items():
            if name not in known:
                TextCrossEncoder.add_custom_model(
                    name,
                    sources=ModelSource(hf=repository),
                    model_file=model_file,
                    description=f"int8-quantized ONNX file of {repository}",
                    license="apache-2.0",
                    size_in_gb=size,
                )
        _registered = True


class RerankError(EmbeddingError):
    """The reranking model could not be loaded or run."""


class Reranker(Protocol):
    @property
    def name(self) -> str: ...

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """One relevance score per text, higher = more relevant. Blocking: run in a worker
        thread."""
        ...


class CrossEncoderReranker:
    """A fastembed cross-encoder, loaded on first use (loading takes about a second, the
    first download longer)."""

    def __init__(
        self,
        model_name: str,
        *,
        cache_dir: Path | None = None,
        max_tokens: int = 512,
        threads: int | None = None,
    ) -> None:
        self._name = model_name
        self.cache_dir = cache_dir
        self.max_tokens = max_tokens
        self.threads = threads
        self._model = None
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return self._name

    def _load(self):
        with self._lock:
            if self._model is None:
                register_quantized_models()
                from fastembed.rerank.cross_encoder import TextCrossEncoder

                try:
                    model = TextCrossEncoder(
                        self._name,
                        cache_dir=str(self.cache_dir) if self.cache_dir else None,
                        threads=self.threads,
                    )
                except Exception as exc:  # download, file or runtime problems
                    raise RerankError(
                        f"could not load the reranking model {self._name!r}: {type(exc).__name__}"
                    ) from exc
                # Question + chunk longer than this are cut from the end of the chunk.
                model.model.tokenizer.enable_truncation(self.max_tokens)
                self._model = model
            return self._model

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        model = self._load()
        try:
            scores = [float(value) for value in model.rerank(query, list(texts))]
        except Exception as exc:
            raise RerankError(f"reranking failed: {type(exc).__name__}") from exc
        if len(scores) != len(texts):
            raise RerankError("the reranking model returned the wrong number of scores")
        return scores


class WordOverlapReranker:
    """A stand-in for tests (no download): the share of the question's words that appear in
    the text. Deterministic and fast; not for real use."""

    name = "word-overlap-v1"

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        words = {word.strip(".,?!:;\"'()").lower() for word in query.split()} - {""}
        if not words:
            return [0.0] * len(texts)
        scores = []
        for text in texts:
            present = {word.strip(".,?!:;\"'()").lower() for word in text.split()}
            scores.append(round(len(words & present) / len(words), 6))
        return scores


def create_reranker(settings: "Settings") -> Reranker:
    """The configured reranker. Nothing is downloaded or loaded until it is first used."""
    if settings.rerank_provider == "word-overlap":
        return WordOverlapReranker()
    return CrossEncoderReranker(
        settings.rerank_model,
        cache_dir=settings.embedding_cache_dir,
        max_tokens=settings.rerank_max_tokens,
        threads=settings.rerank_threads,
    )
