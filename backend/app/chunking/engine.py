"""The chunking engine: from text blocks to chunks.

1. The blocks are put in groups. A chunk never crosses a group border. Metadata-aware: one
   group per section (a heading with no text of its own joins the next section). Otherwise
   the whole document is one group.
2. The strategy cuts each block into units: tokens (fixed), or sentences, lines and words
   (the others). A unit is never bigger than a chunk.
3. Units are packed into chunks of at most `chunk_size_tokens`. The next chunk starts with
   the last units of the previous one, up to `chunk_overlap_tokens` (the overlap).

Every chunk is an exact slice of the version's whole text (`text[start_char:end_char]`), so
it can always be traced back to its place in the document.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import accumulate
from typing import Any

from app.chunking.config import ChunkingConfig, ChunkingStrategy
from app.chunking.embeddings import Embedder, HashingEmbedder, cosine_similarity
from app.chunking.sentences import split_sentences, strip_span
from app.chunking.tokens import ApproximateTokenCounter, Span, TokenCounter

HEADING = "heading"
TABLE = "table"

# Semantic strategy: each sentence border is scored by how similar the sentences just before
# it are to the sentences just after it. Up to 20% of the borders become chunk borders, least
# similar first, but never closer than a quarter of the chunk size to another chunk border.
SEMANTIC_WINDOW = 2
SEMANTIC_BREAK_PERCENT = 20


@dataclass(frozen=True)
class SourceBlock:
    """A block of text from ingestion: where it is in the whole text, and what it is."""

    kind: str
    text: str
    start_char: int
    page_number: int | None = None
    section: str | None = None

    @property
    def end_char(self) -> int:
        return self.start_char + len(self.text)


@dataclass
class TextChunk:
    chunk_index: int
    content: str
    start_char: int
    end_char: int
    token_count: int
    # The page the chunk starts on (PDFs only).
    page_number: int | None
    # section, pages and block_kinds.
    metadata: dict[str, Any]


@dataclass(frozen=True)
class _Unit:
    start: int
    end: int
    tokens: int
    # The first unit of a sentence (or line, or table): the semantic strategy may cut here.
    opens_sentence: bool = False
    # The semantic strategy found a change of topic: start a new chunk here if possible.
    break_before: bool = False


def whole_text(blocks: Sequence[SourceBlock]) -> str:
    """The version's whole text, rebuilt from its blocks (the gaps are blank lines)."""
    parts: list[str] = []
    length = 0
    for block in blocks:
        if block.start_char < length:
            raise ValueError("blocks must be in order and must not overlap")
        parts.append("\n" * (block.start_char - length))
        parts.append(block.text)
        length = block.end_char
    return "".join(parts)


def chunk_blocks(
    blocks: Sequence[SourceBlock],
    config: ChunkingConfig,
    counter: TokenCounter | None = None,
    embedder: Embedder | None = None,
) -> list[TextChunk]:
    """Split a version's blocks into chunks. CPU work: run it in a worker thread for big texts."""
    counter = counter or ApproximateTokenCounter()
    embedder = embedder or HashingEmbedder()
    text = whole_text(blocks)
    spans: list[Span] = []
    for group in _groups(blocks, config.metadata_aware):
        units = [unit for block in group for unit in _block_units(text, block, config, counter)]
        if config.strategy == ChunkingStrategy.SEMANTIC:
            units = _mark_topic_changes(text, units, embedder, config.chunk_size_tokens // 4)
        spans.extend(_pack(units, config))
    locator = BlockLocator(blocks)
    return [_make_chunk(index, text, span, locator, counter) for index, span in enumerate(spans)]


def _groups(blocks: Sequence[SourceBlock], metadata_aware: bool) -> list[list[SourceBlock]]:
    if not metadata_aware:
        return [list(blocks)] if blocks else []
    groups: list[list[SourceBlock]] = []
    for block in blocks:
        if groups and groups[-1][-1].section == block.section:
            groups[-1].append(block)
        else:
            groups.append([block])
    # A section that is only a heading (e.g. a title right before the first subheading) joins
    # the next section, so the heading is never a chunk on its own.
    merged: list[list[SourceBlock]] = []
    waiting: list[SourceBlock] = []
    for group in groups:
        if all(block.kind == HEADING for block in group):
            waiting.extend(group)
        else:
            merged.append(waiting + group)
            waiting = []
    if waiting:
        # Headings at the very end have no section to join: they go with the one before
        # (a document of headings only keeps them as its one group).
        if merged:
            merged[-1].extend(waiting)
        else:
            merged.append(waiting)
    return merged


def _block_units(
    text: str, block: SourceBlock, config: ChunkingConfig, counter: TokenCounter
) -> list[_Unit]:
    size = config.chunk_size_tokens
    span = (block.start_char, block.end_char)
    if config.metadata_aware and block.kind == TABLE:
        tokens = counter.count(block.text)
        if tokens <= size:
            return [_Unit(*span, tokens, opens_sentence=True)]
    if config.strategy == ChunkingStrategy.FIXED:
        return _token_units(text, span, counter)
    if block.kind == TABLE:
        # One unit per row, so a table is only ever cut between rows.
        return _fit_each(text, _relative(span, _lines)(text), [_words], counter, size)
    if config.strategy == ChunkingStrategy.RECURSIVE:
        return _fit(text, span, [split_sentences, _lines, _words], counter, size, opens=True)
    # Sentence and semantic.
    return _fit_each(text, _relative(span, split_sentences)(text), [_lines, _words], counter, size)


Splitter = Callable[[str], list[Span]]


def _fit(
    text: str,
    span: Span,
    splitters: list[Splitter],
    counter: TokenCounter,
    size: int,
    *,
    opens: bool,
) -> list[_Unit]:
    """The span as one unit if it fits; otherwise cut with the first splitter, and each part
    again with the next splitters. Words that are still too big are cut into tokens."""
    start, end = span
    tokens = counter.count(text[start:end])
    if tokens <= size:
        return [_Unit(start, end, tokens, opens_sentence=opens)] if tokens else []
    if not splitters:
        units = _token_units(text, span, counter)
        return [replace(units[0], opens_sentence=opens), *units[1:]]
    parts = _relative(span, splitters[0])(text)
    if len(parts) <= 1:
        return _fit(text, span, splitters[1:], counter, size, opens=opens)
    units: list[_Unit] = []
    for number, part in enumerate(parts):
        units.extend(_fit(text, part, splitters[1:], counter, size, opens=opens and number == 0))
    return units


def _fit_each(
    text: str, parts: list[Span], splitters: list[Splitter], counter: TokenCounter, size: int
) -> list[_Unit]:
    """Every part opens a sentence; parts that are too big are cut further."""
    return [
        unit for part in parts for unit in _fit(text, part, splitters, counter, size, opens=True)
    ]


def _relative(span: Span, splitter: Splitter) -> Callable[[str], list[Span]]:
    """Apply a splitter to text[start:end] and return positions in the whole text."""
    start, end = span

    def split(text: str) -> list[Span]:
        return [(start + a, start + b) for a, b in splitter(text[start:end])]

    return split


def _lines(text: str) -> list[Span]:
    spans = []
    position = 0
    for line in text.split("\n"):
        span = strip_span(text, position, position + len(line))
        if span is not None:
            spans.append(span)
        position += len(line) + 1
    return spans


def _words(text: str) -> list[Span]:
    spans = []
    position = 0
    for word in text.split():
        start = text.index(word, position)
        position = start + len(word)
        spans.append((start, position))
    return spans


def _token_units(text: str, span: Span, counter: TokenCounter) -> list[_Unit]:
    start, end = span
    return [_Unit(start + a, start + b, 1) for a, b in counter.tokenize(text[start:end])]


def _mark_topic_changes(
    text: str, units: list[_Unit], embedder: Embedder, min_tokens: int
) -> list[_Unit]:
    """Set break_before on the first unit of the sentences where the topic seems to change."""
    openings = [index for index, unit in enumerate(units) if unit.opens_sentence]
    if len(openings) < 2:
        return units
    bounds = [*openings, len(units)]
    sentences = [
        text[units[first].start : units[bounds[number + 1] - 1].end]
        for number, first in enumerate(openings)
    ]
    # Tokens before each unit, to keep chunk borders apart.
    before_unit = list(accumulate((unit.tokens for unit in units), initial=0))
    position = [before_unit[first] for first in openings]
    total = before_unit[-1]

    borders = range(1, len(sentences))
    before = [" ".join(sentences[max(0, b - SEMANTIC_WINDOW) : b]) for b in borders]
    after = [" ".join(sentences[b : b + SEMANTIC_WINDOW]) for b in borders]
    vectors = embedder.embed(before + after)
    similarity = {
        b: cosine_similarity(vectors[number], vectors[len(before) + number])
        for number, b in enumerate(borders)
    }

    # Least similar first; ties go to the earlier border, so results never vary.
    candidates = sorted(borders, key=lambda b: (similarity[b], b))
    chosen: list[int] = []
    for border in candidates[: len(candidates) * SEMANTIC_BREAK_PERCENT // 100]:
        at = position[border]
        too_close = min(at, total - at) < min_tokens or any(
            abs(at - position[other]) < min_tokens for other in chosen
        )
        if not too_close:
            chosen.append(border)

    marked = list(units)
    for border in chosen:
        index = openings[border]
        marked[index] = replace(marked[index], break_before=True)
    return marked


def _pack(units: list[_Unit], config: ChunkingConfig) -> list[Span]:
    size = config.chunk_size_tokens
    chunks: list[Span] = []
    current: list[_Unit] = []
    tokens = 0
    for unit in units:
        topic_change = unit.break_before
        if current and (tokens + unit.tokens > size or topic_change):
            chunks.append((current[0].start, current[-1].end))
            # No overlap across a change of topic: the old topic does not belong to the new one.
            current = [] if topic_change else _overlap(current, config.chunk_overlap_tokens)
            tokens = sum(kept.tokens for kept in current)
            while current and tokens + unit.tokens > size:
                tokens -= current.pop(0).tokens
        current.append(unit)
        tokens += unit.tokens
    if current:
        chunks.append((current[0].start, current[-1].end))
    return chunks


def _overlap(units: list[_Unit], limit: int) -> list[_Unit]:
    """The last units, as many as fit in `limit` tokens."""
    kept: list[_Unit] = []
    tokens = 0
    for unit in reversed(units):
        if tokens + unit.tokens > limit:
            break
        kept.insert(0, unit)
        tokens += unit.tokens
    return kept


class BlockLocator:
    """Finds the blocks a chunk touches, quickly, even for documents with many blocks."""

    def __init__(self, blocks: Sequence[SourceBlock]) -> None:
        self.blocks = list(blocks)
        self.starts = [block.start_char for block in self.blocks]
        self.ends = [block.end_char for block in self.blocks]

    def touching(self, start: int, end: int) -> list[SourceBlock]:
        first = bisect_right(self.ends, start)
        last = bisect_left(self.starts, end)
        return self.blocks[first:last]


def _make_chunk(
    index: int, text: str, span: Span, locator: BlockLocator, counter: TokenCounter
) -> TextChunk:
    start, end = span
    content = text[start:end]
    blocks = locator.touching(start, end)
    pages = sorted({block.page_number for block in blocks if block.page_number is not None})
    return TextChunk(
        chunk_index=index,
        content=content,
        start_char=start,
        end_char=end,
        token_count=counter.count(content),
        page_number=pages[0] if pages else None,
        metadata={
            "section": next((b.section for b in blocks if b.section is not None), None),
            # Every section the chunk touches, in order (the evidence check matches questions
            # against them: a piece can hold an empty section and the next one).
            "sections": list(dict.fromkeys(b.section for b in blocks if b.section is not None))[
                :10
            ],
            "pages": pages,
            "block_kinds": sorted({block.kind for block in blocks}),
        },
    )
