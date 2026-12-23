"""Download the configured embedding and reranking models into `KNOWRIX_EMBEDDING_CACHE_DIR`
(Phase 20): the production image runs this while it is built, so containers start with the
models inside and never download at runtime.

    uv run python -m app.prefetch             # download
    python -m app.prefetch --verify           # download, then check every file (the image does)

`--verify` fails unless every downloaded file is listed in `PINNED` with the same SHA-256: a
changed or replaced file on Hugging Face stops the build instead of reaching production. After
choosing another model, review its files and add their hashes (`--print-checksums`).
"""

import hashlib
import logging
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.embeddings.factory import create_embedding_model
from app.retrieval.rerank import create_reranker

logger = logging.getLogger("knowrix.prefetch")

# Hugging Face repository folder / revision / file → SHA-256. Recorded 2026-12-23 from the image
# and identical to the copies downloaded on the development laptop in Phases 7 and 11.
BGE_SMALL = (
    "models--Qdrant--bge-small-en-v1.5-onnx-Q/snapshots/aa8f8b060edb00e03bfdd08813a2949946c8ba55"
)
MINILM_L6 = (
    "models--Xenova--ms-marco-MiniLM-L-6-v2/snapshots/a09144355adeed5f58c8ed011d209bf8ee5a1fec"
)
PINNED = {
    BGE_SMALL: {
        "config.json": "13582bcf2effc85b7bf3d3f5532e686bc1c9ce86bb009d10f0ec33cbe92299dd",
        "model_optimized.onnx": "51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431",
        "special_tokens_map.json": (
            "5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a"
        ),
        "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        "tokenizer_config.json": "0b29c7bfc889e53b36d9dd3e686dd4300f6525110eaa98c76a5dafceb2029f53",
    },
    MINILM_L6: {
        "config.json": "d827779a72d27ae68cf878a6fc2e954542663fe21ca515d9f4783fc96be2d37e",
        "onnx/model_quantized.onnx": (
            "e9d8ebf845c413e981c175bfe49a3bfa9b3dcce2a3ba54875ee5df5a58639fbe"
        ),
        "special_tokens_map.json": (
            "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3"
        ),
        "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        "tokenizer_config.json": "0b29c7bfc889e53b36d9dd3e686dd4300f6525110eaa98c76a5dafceb2029f53",
    },
}


def checksums(cache_dir: Path) -> dict[str, str]:
    """Every downloaded model file (relative path, links followed) and its SHA-256."""
    found = {}
    for path in sorted(cache_dir.glob("models--*/snapshots/*/**/*")):
        if path.is_file():
            found[path.relative_to(cache_dir).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return found


def verify(cache_dir: Path, pinned: dict[str, dict[str, str]] = PINNED) -> list[str]:
    """Problems: files that are not pinned, differ, or are missing. Empty when all match."""
    expected = {
        f"{snapshot}/{name}": digest
        for snapshot, files in pinned.items()
        for name, digest in files.items()
    }
    found = checksums(cache_dir)
    problems = [f"not pinned: {path}" for path in found if path not in expected]
    problems += [
        f"different: {path}"
        for path, digest in found.items()
        if expected.get(path, digest) != digest
    ]
    problems += [f"missing: {path}" for path in expected if path not in found]
    return problems


def main() -> int:
    settings = get_settings()
    configure_logging("INFO", "console")
    if "--print-checksums" in sys.argv:
        for path, digest in checksums(settings.embedding_cache_dir).items():
            print(digest, path)
        return 0
    vector = create_embedding_model(settings).embed_query("warm up")
    logger.info(
        "embedding model ready", extra={"model": settings.embedding_model, "dims": len(vector)}
    )
    if settings.rerank_enabled:
        create_reranker(settings).score("warm up", ["a passage"])
        logger.info("reranking model ready", extra={"model": settings.rerank_model})
    if "--verify" in sys.argv:
        problems = verify(settings.embedding_cache_dir)
        for problem in problems:
            logger.error("model file check failed", extra={"problem": problem})
        if problems:
            return 1
        logger.info("every model file matches its pinned checksum")
    return 0


if __name__ == "__main__":
    sys.exit(main())
