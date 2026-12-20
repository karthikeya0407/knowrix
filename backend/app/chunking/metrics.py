"""Numbers that describe a set of chunks, to compare strategies and settings with facts.

None of these measure search quality: that needs questions with known answers, which arrive
with retrieval (Phase 8). They show the shape of the chunks and whether rules are kept.
"""

import math
import statistics
from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from itertools import accumulate
from typing import Any

from app.chunking.config import ChunkingConfig
from app.chunking.engine import HEADING, TABLE, BlockLocator, SourceBlock, TextChunk, whole_text
from app.chunking.sentences import split_sentences
from app.chunking.tokens import ApproximateTokenCounter, TokenCounter


@dataclass
class ChunkMetrics:
    chunk_count: int
    tokens_min: int
    tokens_mean: float
    tokens_median: float
    tokens_p95: int
    tokens_max: int
    # Chunks bigger than the chunk size. Must always be 0.
    over_limit: int
    # Share of chunks smaller than a quarter of the chunk size (many small chunks = fragments).
    small_share: float
    # Share of chunks that end where a sentence, line of a table or block ends.
    sentence_end_share: float
    # Tables small enough for one chunk that were still cut into several chunks.
    tables_split: int
    # Chunks with text (not headings) from more than one section.
    section_crossings: int
    # How much text is repeated because of overlap: 0.1 = 10% more tokens than the document.
    overlap_ratio: float
    # Share of the document's visible characters that are in at least one chunk. Must be 1.0.
    coverage: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def measure(
    blocks: Sequence[SourceBlock],
    chunks: Sequence[TextChunk],
    config: ChunkingConfig,
    counter: TokenCounter | None = None,
) -> ChunkMetrics:
    counter = counter or ApproximateTokenCounter()
    text = whole_text(blocks)
    sizes = sorted(chunk.token_count for chunk in chunks) or [0]
    document_tokens = counter.count(text)
    ends = _sentence_ends(blocks)
    locator = BlockLocator(blocks)
    return ChunkMetrics(
        chunk_count=len(chunks),
        tokens_min=sizes[0],
        tokens_mean=round(statistics.fmean(sizes), 1),
        tokens_median=statistics.median(sizes),
        # Nearest-rank percentile: the smallest size that 95% of chunks do not exceed.
        tokens_p95=sizes[max(0, math.ceil(0.95 * len(sizes)) - 1)],
        tokens_max=sizes[-1],
        over_limit=sum(1 for size in sizes if size > config.chunk_size_tokens),
        small_share=_share(chunks, lambda c: c.token_count < config.chunk_size_tokens // 4),
        sentence_end_share=_share(chunks, lambda c: c.end_char in ends),
        tables_split=_tables_split(blocks, chunks, config, counter),
        section_crossings=sum(1 for chunk in chunks if len(_sections(locator, chunk)) > 1),
        overlap_ratio=(
            round(sum(chunk.token_count for chunk in chunks) / document_tokens - 1, 4)
            if document_tokens
            else 0.0
        ),
        coverage=_coverage(text, chunks),
    )


def _share(chunks: Sequence[TextChunk], condition: Callable[[TextChunk], bool]) -> float:
    if not chunks:
        return 0.0
    return round(sum(1 for chunk in chunks if condition(chunk)) / len(chunks), 4)


def _sentence_ends(blocks: Sequence[SourceBlock]) -> set[int]:
    """Positions where a sentence, a table row or a block ends."""
    ends: set[int] = set()
    for block in blocks:
        ends.add(block.end_char)
        if block.kind == TABLE:
            position = block.start_char
            for line in block.text.split("\n"):
                position += len(line)
                ends.add(position)
                position += 1
        else:
            ends.update(block.start_char + end for _, end in split_sentences(block.text))
    return ends


def _tables_split(
    blocks: Sequence[SourceBlock],
    chunks: Sequence[TextChunk],
    config: ChunkingConfig,
    counter: TokenCounter,
) -> int:
    ordered = sorted(chunks, key=lambda chunk: chunk.start_char)
    starts = [chunk.start_char for chunk in ordered]
    # The furthest end of all chunks that start at or before each chunk's start.
    furthest = list(accumulate((chunk.end_char for chunk in ordered), max))
    split = 0
    for block in blocks:
        if block.kind != TABLE or counter.count(block.text) > config.chunk_size_tokens:
            continue
        # A table is whole if a chunk that starts at or before it also ends at or after it.
        last = bisect_right(starts, block.start_char) - 1
        split += last < 0 or furthest[last] < block.end_char
    return split


def _sections(locator: BlockLocator, chunk: TextChunk) -> set[str | None]:
    blocks = locator.touching(chunk.start_char, chunk.end_char)
    return {block.section for block in blocks if block.kind != HEADING}


def _coverage(text: str, chunks: Sequence[TextChunk]) -> float:
    covered = bytearray(len(text))
    for chunk in chunks:
        covered[chunk.start_char : chunk.end_char] = b"\x01" * (chunk.end_char - chunk.start_char)
    visible = [index for index, char in enumerate(text) if not char.isspace()]
    if not visible:
        return 1.0
    return round(sum(covered[index] for index in visible) / len(visible), 4)
