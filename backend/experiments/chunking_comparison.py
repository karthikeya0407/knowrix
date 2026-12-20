"""Experiment D, part 1: compare chunking strategies, sizes and metadata-awareness.

Every Markdown file in a folder is read with the real ingestion pipeline, then chunked with
each combination of settings. The numbers describe the chunks (sizes, sentence ends, split
tables, mixed sections, overlap) and how long chunking took. They do not measure search
quality: that needs questions with known answers (Experiment D, part 2, with retrieval).

Run from the backend folder:
    uv run python -m experiments.chunking_comparison ../docs
"""

import argparse
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from app.chunking.config import ChunkingConfig, ChunkingStrategy
from app.chunking.engine import SourceBlock, TextChunk, chunk_blocks, whole_text
from app.chunking.metrics import measure
from app.chunking.tokens import ApproximateTokenCounter
from app.core.files import MARKDOWN
from app.ingestion.pipeline import extract_document

SIZES = (256, 512, 1024)
# The overlap is one eighth of the chunk size in every run.
OVERLAP_SHARE = 8
REPEATS = 5
COUNTER = ApproximateTokenCounter()


@dataclass
class Row:
    strategy: str
    size: int
    aware: bool
    chunks: int
    tokens_mean: float
    tokens_median: float
    tokens_p95: int
    over_limit: int
    small_share: float
    sentence_end_share: float
    tables_split: int
    section_crossings: int
    overlap_ratio: float
    coverage_min: float
    milliseconds: float


def load_corpus(folder: Path) -> dict[str, list[SourceBlock]]:
    corpus = {}
    for path in sorted(folder.rglob("*.md")):
        extracted = extract_document(path.read_bytes(), MARKDOWN, max_pages=2000)
        corpus[path.relative_to(folder).as_posix()] = [
            SourceBlock(
                str(item.block.kind),
                item.block.text,
                item.start_char,
                item.block.page_number,
                item.block.section,
            )
            for item in extracted.blocks
        ]
    return corpus


def run(corpus: dict[str, list[SourceBlock]], config: ChunkingConfig) -> Row:
    timings = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        results = {name: chunk_blocks(blocks, config, COUNTER) for name, blocks in corpus.items()}
        timings.append(time.perf_counter() - started)

    every_chunk: list[TextChunk] = [chunk for chunks in results.values() for chunk in chunks]
    sizes = sorted(chunk.token_count for chunk in every_chunk)
    metrics = [measure(corpus[name], chunks, config, COUNTER) for name, chunks in results.items()]
    total = len(every_chunk)

    def weighted(field: str) -> float:
        """A share over all chunks of the corpus, not an average of per-file shares."""
        return round(sum(getattr(m, field) * m.chunk_count for m in metrics) / total, 3)

    corpus_tokens = sum(COUNTER.count(whole_text(blocks)) for blocks in corpus.values())
    return Row(
        strategy=str(config.strategy),
        size=config.chunk_size_tokens,
        aware=config.metadata_aware,
        chunks=total,
        tokens_mean=round(statistics.fmean(sizes), 1),
        tokens_median=statistics.median(sizes),
        tokens_p95=sizes[max(0, -(-95 * total // 100) - 1)],
        over_limit=sum(m.over_limit for m in metrics),
        small_share=weighted("small_share"),
        sentence_end_share=weighted("sentence_end_share"),
        tables_split=sum(m.tables_split for m in metrics),
        section_crossings=sum(m.section_crossings for m in metrics),
        overlap_ratio=round(sum(sizes) / corpus_tokens - 1, 3),
        coverage_min=min(m.coverage for m in metrics),
        milliseconds=round(statistics.median(timings) * 1000, 1),
    )


def describe_corpus(corpus: dict[str, list[SourceBlock]]) -> str:
    blocks = [block for blocks in corpus.values() for block in blocks]
    tokens = sum(COUNTER.count(whole_text(file_blocks)) for file_blocks in corpus.values())
    sections = sum(len({block.section for block in file_blocks}) for file_blocks in corpus.values())
    tables = sum(1 for block in blocks if block.kind == "table")
    return (
        f"{len(corpus)} files, {len(blocks)} blocks, {tables} tables, {sections} sections, "
        f"{tokens} tokens ({COUNTER.name})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="a folder of Markdown files")
    folder = parser.parse_args().folder
    corpus = load_corpus(folder)
    print(f"Corpus: {describe_corpus(corpus)}")
    print(f"Overlap: chunk size / {OVERLAP_SHARE}. Time: median of {REPEATS} runs, whole corpus.")
    print()
    print(
        "| Strategy | Size | Metadata-aware | Chunks | Mean | Median | p95 | Over limit "
        "| Small | Sentence ends | Tables split | Mixed sections | Overlap | Coverage | ms |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for strategy in ChunkingStrategy:
        for size in SIZES:
            for aware in (False, True):
                config = ChunkingConfig(strategy, size, size // OVERLAP_SHARE, aware)
                row = run(corpus, config)
                print(
                    f"| {row.strategy} | {row.size} | {'yes' if row.aware else 'no'} "
                    f"| {row.chunks} | {row.tokens_mean} | {row.tokens_median} "
                    f"| {row.tokens_p95} | {row.over_limit} | {row.small_share:.1%} "
                    f"| {row.sentence_end_share:.1%} | {row.tables_split} "
                    f"| {row.section_crossings} | {row.overlap_ratio:.1%} "
                    f"| {row.coverage_min:.0%} | {row.milliseconds} |"
                )


if __name__ == "__main__":
    main()
