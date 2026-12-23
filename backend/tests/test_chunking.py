"""Chunking: token counting, sentences, the four strategies, overlap, metadata and metrics.

No database is needed: blocks are built in memory, exactly as ingestion would return them.
"""

import pytest

from app.chunking.config import ChunkingConfig, ChunkingStrategy
from app.chunking.embeddings import HashingEmbedder, cosine_similarity
from app.chunking.engine import SourceBlock, TextChunk, chunk_blocks, whole_text
from app.chunking.metrics import measure
from app.chunking.sentences import split_sentences
from app.chunking.tokens import ApproximateTokenCounter

COUNTER = ApproximateTokenCounter()
ALL_STRATEGIES = list(ChunkingStrategy)

# Each sentence is 5 tokens: four words of at most six letters, and a full stop.
CATS = [
    "Cats purr when happy.",
    "Kitty chases yarn balls.",
    "Cats nap all day.",
    "Kitty drinks warm milk.",
    "Cats groom their fur.",
    "Kitty climbs tall trees.",
]
DATABASES = [
    "Index files speed query.",
    "Tables store data rows.",
    "Query scans table index.",
    "Tables lock data rows.",
    "Index files cost disk.",
    "Query joins table rows.",
]


def make_blocks(*items: tuple) -> list[SourceBlock]:
    """Blocks joined by blank lines, like ingestion: (kind, text[, section[, page]])."""
    blocks = []
    position = 0
    for kind, text, *rest in items:
        section = rest[0] if rest else None
        page = rest[1] if len(rest) > 1 else None
        blocks.append(SourceBlock(kind, text, position, page, section))
        position += len(text) + 2
    return blocks


def config(
    strategy: ChunkingStrategy, size: int = 32, overlap: int = 0, aware: bool = False
) -> ChunkingConfig:
    return ChunkingConfig(strategy, size, overlap, aware)


def sample_document() -> list[SourceBlock]:
    """Two sections with paragraphs, a table and a long sentence without punctuation."""
    return make_blocks(
        ("heading", "Pets", "Pets"),
        ("paragraph", " ".join(CATS), "Pets"),
        ("table", "Name | Age\nTom | 3\nKit | 1", "Pets"),
        ("heading", "Storage", "Storage"),
        ("paragraph", " ".join(DATABASES), "Storage"),
        ("paragraph", " ".join(["word"] * 80), "Storage"),
    )


# --- Tokens ---------------------------------------------------------------------------------


def test_short_words_are_one_token_and_long_words_are_cut_every_six_letters() -> None:
    # The, chunki + ng, engine, "."
    assert COUNTER.count("The chunking engine.") == 5


def test_numbers_are_one_token_per_three_digits_and_punctuation_is_one_token_each() -> None:
    assert COUNTER.count("2026") == 2
    assert COUNTER.count("3.14") == 3
    assert COUNTER.count("a, b!") == 4


def test_letters_outside_ascii_are_one_token_each() -> None:
    assert COUNTER.count("café") == 4


def test_tokens_never_include_spaces_and_empty_text_has_none() -> None:
    text = "  Hello   world  "
    assert [text[start:end] for start, end in COUNTER.tokenize(text)] == ["Hello", "world"]
    assert COUNTER.count("   ") == 0


# --- Sentences ------------------------------------------------------------------------------


def sentences(text: str) -> list[str]:
    return [text[start:end] for start, end in split_sentences(text)]


def test_sentences_end_at_full_stops_question_and_exclamation_marks() -> None:
    assert sentences("One here. Two there! Three? ") == ["One here.", "Two there!", "Three?"]


def test_abbreviations_initials_and_decimals_do_not_end_a_sentence() -> None:
    text = "Dr. Smith met J. Doe at 3.5 pm, e.g. after lunch. Then they left."
    assert sentences(text) == [
        "Dr. Smith met J. Doe at 3.5 pm, e.g. after lunch.",
        "Then they left.",
    ]


def test_a_lowercase_word_after_a_full_stop_continues_the_sentence() -> None:
    assert sentences("See part 2. then go on. Done.") == ["See part 2. then go on.", "Done."]


def test_quotes_after_the_full_stop_stay_with_the_sentence() -> None:
    assert sentences('He said "stop." She waited.') == ['He said "stop."', "She waited."]


def test_wrapped_lines_are_not_sentence_ends_but_list_items_and_blank_lines_are() -> None:
    text = "A long line\nthat wraps. Next one.\n- first item\n- second item\n\nNew part"
    assert sentences(text) == [
        "A long line\nthat wraps.",
        "Next one.",
        "- first item",
        "- second item",
        "New part",
    ]


# --- Embeddings -----------------------------------------------------------------------------


def test_hashing_embeddings_are_repeatable_and_similar_for_shared_words() -> None:
    embedder = HashingEmbedder()
    cats, more_cats, databases = embedder.embed([CATS[0] + CATS[2], CATS[4], DATABASES[0]])
    assert embedder.embed([CATS[0] + CATS[2]])[0] == cats
    assert cosine_similarity(cats, cats) == pytest.approx(1.0)
    assert cosine_similarity(cats, more_cats) > cosine_similarity(cats, databases)


def test_text_with_only_common_words_has_an_empty_vector() -> None:
    (vector,) = HashingEmbedder().embed(["the and with"])
    assert not any(vector)
    assert cosine_similarity(vector, vector) == 0.0


# --- Configuration --------------------------------------------------------------------------


@pytest.mark.parametrize(("size", "overlap"), [(31, 0), (8193, 0), (100, 100), (100, -1)])
def test_impossible_sizes_and_overlaps_are_refused(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        ChunkingConfig(ChunkingStrategy.FIXED, size, overlap)


def test_the_configuration_is_described_for_storage() -> None:
    assert ChunkingConfig().describe("approximate-v1") == {
        "strategy": "recursive",
        "chunk_size_tokens": 512,
        "chunk_overlap_tokens": 64,
        "metadata_aware": True,
        "token_counter": "approximate-v1",
    }


# --- Rules every strategy keeps -------------------------------------------------------------


@pytest.mark.parametrize("aware", [False, True])
@pytest.mark.parametrize("strategy", ALL_STRATEGIES)
def test_every_chunk_is_an_exact_slice_within_the_limit_and_all_text_is_covered(
    strategy: ChunkingStrategy, aware: bool
) -> None:
    blocks = sample_document()
    text = whole_text(blocks)
    settings = config(strategy, size=40, overlap=8, aware=aware)
    chunks = chunk_blocks(blocks, settings)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.content == text[chunk.start_char : chunk.end_char]
        assert chunk.content == chunk.content.strip()
        assert 0 < chunk.token_count <= 40
    metrics = measure(blocks, chunks, settings)
    assert metrics.coverage == 1.0
    assert metrics.over_limit == 0


@pytest.mark.parametrize("strategy", ALL_STRATEGIES)
def test_the_same_input_always_gives_the_same_chunks(strategy: ChunkingStrategy) -> None:
    settings = config(strategy, size=40, overlap=8, aware=True)
    assert chunk_blocks(sample_document(), settings) == chunk_blocks(sample_document(), settings)


def test_no_blocks_give_no_chunks() -> None:
    assert chunk_blocks([], ChunkingConfig()) == []


def test_blocks_out_of_order_are_refused() -> None:
    with pytest.raises(ValueError):
        whole_text([SourceBlock("paragraph", "late", 10), SourceBlock("paragraph", "early", 0)])


# --- Fixed ----------------------------------------------------------------------------------


def test_fixed_chunks_have_exactly_the_size_and_share_exactly_the_overlap() -> None:
    # "w12" is 2 tokens (w, 12): 200 tokens in all.
    blocks = make_blocks(("paragraph", " ".join(f"w{number}" for number in range(100))))
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.FIXED, size=40, overlap=10))
    assert [chunk.token_count for chunk in chunks[:-1]] == [40] * (len(chunks) - 1)
    text = whole_text(blocks)
    for before, after in zip(chunks, chunks[1:], strict=False):
        assert COUNTER.count(text[after.start_char : before.end_char]) == 10


# --- Recursive ------------------------------------------------------------------------------


def test_recursive_keeps_paragraphs_whole_when_they_fit() -> None:
    blocks = make_blocks(*[("paragraph", sentence) for sentence in CATS + DATABASES])
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.RECURSIVE, size=32))
    starts = {block.start_char for block in blocks}
    ends = {block.end_char for block in blocks}
    assert [chunk.token_count for chunk in chunks] == [30, 30]
    assert all(chunk.start_char in starts and chunk.end_char in ends for chunk in chunks)


def test_recursive_cuts_a_paragraph_that_is_too_long_at_sentence_ends() -> None:
    blocks = make_blocks(("paragraph", " ".join(CATS + DATABASES)))
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.RECURSIVE, size=32))
    assert [chunk.content for chunk in chunks] == [" ".join(CATS), " ".join(DATABASES)]


# --- Sentence -------------------------------------------------------------------------------


def test_sentence_chunks_contain_whole_sentences_even_across_paragraphs() -> None:
    blocks = make_blocks(
        ("paragraph", " ".join(CATS[:4])), ("paragraph", " ".join(CATS[4:] + DATABASES))
    )
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.SENTENCE, size=32))
    assert [chunk.token_count for chunk in chunks] == [30, 30]
    assert chunks[0].content == " ".join(CATS[:4]) + "\n\n" + " ".join(CATS[4:])
    assert all(chunk.content.endswith(".") for chunk in chunks)


def test_a_sentence_bigger_than_a_chunk_is_cut_between_words() -> None:
    blocks = make_blocks(("paragraph", " ".join(["word"] * 100)))
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.SENTENCE, size=32))
    assert [chunk.token_count for chunk in chunks] == [32, 32, 32, 4]
    assert all(chunk.content.split() == ["word"] * chunk.token_count for chunk in chunks)


# --- Semantic -------------------------------------------------------------------------------


def test_semantic_starts_a_new_chunk_where_the_topic_changes() -> None:
    blocks = make_blocks(("paragraph", " ".join(CATS + DATABASES)))
    # Everything (60 tokens) would fit in one chunk: only the change of topic can cut it.
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.SEMANTIC, size=64, overlap=20))
    border = whole_text(blocks).index(DATABASES[0])
    assert len(chunks) > 1
    # The database text starts its own chunk, without overlap from the text about cats.
    assert any(chunk.start_char == border for chunk in chunks)
    assert all(not chunk.start_char < border < chunk.end_char for chunk in chunks)


def test_sentence_strategy_ignores_topics_and_fills_chunks() -> None:
    blocks = make_blocks(("paragraph", " ".join(CATS + DATABASES)))
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.SENTENCE, size=64, overlap=20))
    assert len(chunks) == 1


# --- Metadata-aware -------------------------------------------------------------------------


def test_metadata_aware_chunks_never_mix_sections() -> None:
    blocks = make_blocks(
        ("heading", "Pets", "Pets"),
        ("paragraph", CATS[0], "Pets"),
        ("heading", "Storage", "Storage"),
        ("paragraph", DATABASES[0], "Storage"),
    )
    mixed = chunk_blocks(blocks, config(ChunkingStrategy.RECURSIVE, size=512))
    separate = chunk_blocks(blocks, config(ChunkingStrategy.RECURSIVE, size=512, aware=True))
    assert len(mixed) == 1
    assert [chunk.content for chunk in separate] == [
        f"Pets\n\n{CATS[0]}",
        f"Storage\n\n{DATABASES[0]}",
    ]
    assert [chunk.metadata["section"] for chunk in separate] == ["Pets", "Storage"]


def test_a_heading_with_no_text_of_its_own_joins_the_next_section() -> None:
    blocks = make_blocks(
        ("heading", "Guide", "Guide"),
        ("heading", "Pets", "Pets"),
        ("paragraph", CATS[0], "Pets"),
    )
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.SENTENCE, size=512, aware=True))
    assert [chunk.content for chunk in chunks] == [f"Guide\n\nPets\n\n{CATS[0]}"]


def test_a_heading_at_the_very_end_joins_the_section_before() -> None:
    """KI-099: an empty last section (a résumé ending in a bare "ACHIEVEMENTS") is not a chunk of
    its own, which would win searches for that word with nothing to quote."""
    blocks = make_blocks(
        ("heading", "Pets", "Pets"),
        ("paragraph", CATS[0], "Pets"),
        ("heading", "ACHIEVEMENTS", "ACHIEVEMENTS"),
    )
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.RECURSIVE, size=512, aware=True))
    assert [chunk.content for chunk in chunks] == [f"Pets\n\n{CATS[0]}\n\nACHIEVEMENTS"]
    # Every section the chunk touches is recorded (the evidence check matches against them).
    assert chunks[0].metadata["sections"] == ["Pets", "ACHIEVEMENTS"]
    only_headings = make_blocks(("heading", "Title", "Title"))
    only = chunk_blocks(only_headings, config(ChunkingStrategy.RECURSIVE, size=512, aware=True))
    assert [chunk.content for chunk in only] == ["Title"]


def test_a_table_that_fits_is_never_split_when_metadata_aware() -> None:
    # Each row is 5 tokens (row, 0, |, value, 0): 30 tokens in all.
    table = "\n".join(f"row {number} | value {number}" for number in range(6))
    blocks = make_blocks(("paragraph", " ".join(CATS[:4])), ("table", table))
    plain = config(ChunkingStrategy.FIXED, size=32)
    aware = config(ChunkingStrategy.FIXED, size=32, aware=True)
    assert measure(blocks, chunk_blocks(blocks, plain), plain).tables_split == 1
    assert measure(blocks, chunk_blocks(blocks, aware), aware).tables_split == 0
    assert chunk_blocks(blocks, aware)[-1].content == table


def test_a_table_that_is_too_big_is_cut_between_rows() -> None:
    rows = [f"row {number} | value {number}" for number in range(20)]  # 100 tokens
    blocks = make_blocks(("table", "\n".join(rows)))
    chunks = chunk_blocks(blocks, config(ChunkingStrategy.SENTENCE, size=32, aware=True))
    assert [chunk.content.split("\n") for chunk in chunks] == [
        rows[0:6],
        rows[6:12],
        rows[12:18],
        rows[18:20],
    ]


def test_chunks_remember_their_pages_section_and_kinds_of_blocks() -> None:
    blocks = make_blocks(
        ("heading", "Pets", "Pets", 2),
        ("paragraph", CATS[0], "Pets", 2),
        ("table", "Name | Age", "Pets", 3),
    )
    (chunk,) = chunk_blocks(blocks, config(ChunkingStrategy.RECURSIVE, size=512, aware=True))
    assert chunk.page_number == 2
    assert chunk.metadata == {
        "section": "Pets",
        "sections": ["Pets"],
        "pages": [2, 3],
        "block_kinds": ["heading", "paragraph", "table"],
    }


# --- Metrics --------------------------------------------------------------------------------


def test_metrics_describe_sizes_overlap_and_section_crossings() -> None:
    blocks = sample_document()
    settings = config(ChunkingStrategy.FIXED, size=40, overlap=10)
    chunks = chunk_blocks(blocks, settings)
    metrics = measure(blocks, chunks, settings)
    assert metrics.chunk_count == len(chunks)
    assert metrics.tokens_max == 40
    assert metrics.tokens_min <= metrics.tokens_median <= metrics.tokens_p95 <= 40
    assert metrics.overlap_ratio > 0
    assert metrics.section_crossings >= 1
    aware = config(ChunkingStrategy.FIXED, size=40, overlap=10, aware=True)
    assert measure(blocks, chunk_blocks(blocks, aware), aware).section_crossings == 0


def test_metrics_notice_chunks_that_end_inside_a_sentence() -> None:
    blocks = make_blocks(("paragraph", CATS[0]))
    settings = config(ChunkingStrategy.FIXED, size=32)
    cut = TextChunk(0, "Cats purr", 0, 9, 2, None, {})
    whole = TextChunk(0, CATS[0], 0, len(CATS[0]), 5, None, {})
    assert measure(blocks, [cut], settings).sentence_end_share == 0.0
    # 8 of the sentence's 18 visible characters are in a chunk.
    assert measure(blocks, [cut], settings).coverage == pytest.approx(8 / 18, abs=1e-4)
    assert measure(blocks, [whole], settings).sentence_end_share == 1.0
