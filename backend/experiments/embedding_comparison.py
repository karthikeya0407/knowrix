"""Experiment E, part 1: compare embedding models on this machine (speed, size, input limits).

Every Markdown file in a folder is read with the real ingestion pipeline and chunked with the
default settings (recursive, 512 tokens, 64 overlap, metadata-aware). Each model then embeds
every chunk. Measured per model:

- load time (files already downloaded), embedding time and chunks per second (best of runs);
- the chunks' length in the model's own tokens, compared with the approximate counter used
  for chunking (KNOWN_ISSUES KI-034), and how many chunks exceed the model's input limit
  (the model only sees their beginning);
- vector size and storage per vector.

It does not measure search quality: that needs questions with known answers (Experiment E,
part 2, in Phase 8). Models are downloaded into the cache folder on first use.

Run from the backend folder:
    uv run python -m experiments.embedding_comparison ../docs
"""

import argparse
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from app.chunking.config import ChunkingConfig
from app.chunking.engine import chunk_blocks
from app.chunking.tokens import ApproximateTokenCounter
from app.embeddings.fastembed_model import FastEmbedModel
from app.embeddings.validation import validate_vectors
from experiments.chunking_comparison import load_corpus

MODELS = (
    "BAAI/bge-small-en-v1.5",
    "sentence-transformers/all-MiniLM-L6-v2",
    "snowflake/snowflake-arctic-embed-s",
    "BAAI/bge-base-en-v1.5",
)
REPEATS = 3
COUNTER = ApproximateTokenCounter()


@dataclass
class Row:
    model: str
    dimensions: int
    max_tokens: int
    load_seconds: float
    embed_seconds: float
    chunks_per_second: float
    real_tokens_mean: float
    real_tokens_p95: int
    real_per_approx: float
    truncated: int
    bytes_per_vector: int


def percentile_95(values: list[int]) -> int:
    ordered = sorted(values)
    return ordered[max(0, -(-95 * len(ordered) // 100) - 1)]


def measure_model(name: str, texts: list[str], approx: list[int], cache: Path) -> Row:
    # Make sure the files are downloaded, so the load time below is only loading.
    FastEmbedModel(name, cache_dir=cache).spec()
    started = time.perf_counter()
    model = FastEmbedModel(name, cache_dir=cache, batch_size=32)
    spec = model.spec()
    load_seconds = time.perf_counter() - started

    timings = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        vectors = model.embed_documents(texts)
        timings.append(time.perf_counter() - started)
    validate_vectors(vectors, len(texts), spec.dimensions)

    real = model.count_tokens(texts)
    best = min(timings)
    return Row(
        model=name,
        dimensions=spec.dimensions,
        max_tokens=model.max_tokens,
        load_seconds=round(load_seconds, 2),
        embed_seconds=round(best, 2),
        chunks_per_second=round(len(texts) / best, 1),
        real_tokens_mean=round(statistics.fmean(real), 1),
        real_tokens_p95=percentile_95(real),
        real_per_approx=round(sum(real) / sum(approx), 3),
        truncated=sum(1 for tokens in real if tokens > model.max_tokens),
        # pgvector stores 4 bytes per dimension plus an 8-byte header.
        bytes_per_vector=4 * spec.dimensions + 8,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiment E, part 1")
    parser.add_argument("folder", type=Path, help="folder with Markdown files (the corpus)")
    parser.add_argument("--cache", type=Path, default=Path(".models"))
    parser.add_argument("--models", nargs="*", default=list(MODELS))
    args = parser.parse_args()

    corpus = load_corpus(args.folder)
    config = ChunkingConfig()
    chunks = [
        chunk for blocks in corpus.values() for chunk in chunk_blocks(blocks, config, COUNTER)
    ]
    texts = [chunk.content for chunk in chunks]
    approx = [chunk.token_count for chunk in chunks]
    print(
        f"corpus: {len(corpus)} files, {len(texts)} chunks, {sum(approx)} approximate tokens, "
        f"chunking {config.describe(COUNTER.name)}"
    )

    header = (
        "| Model | Dims | Limit | Load s | Embed s | Chunks/s | Real tokens mean | p95 "
        "| Real / approx | Over limit | Bytes/vector |"
    )
    print(header)
    print("|---" * 11 + "|")
    for name in args.models:
        row = measure_model(name, texts, approx, args.cache)
        print(
            f"| {row.model} | {row.dimensions} | {row.max_tokens} | {row.load_seconds} "
            f"| {row.embed_seconds} | {row.chunks_per_second} | {row.real_tokens_mean} "
            f"| {row.real_tokens_p95} | {row.real_per_approx} | {row.truncated} "
            f"| {row.bytes_per_vector} |"
        )


if __name__ == "__main__":
    main()
