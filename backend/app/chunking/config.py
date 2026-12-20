"""How to chunk: the strategy, the size of a chunk and how much neighbouring chunks share."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class ChunkingStrategy(StrEnum):
    # Every chunk has exactly the chosen number of tokens (the last one fewer), cut anywhere.
    FIXED = "fixed"
    # Whole paragraphs when they fit; otherwise sentences, then lines, then words.
    RECURSIVE = "recursive"
    # Whole sentences, as many as fit.
    SENTENCE = "sentence"
    # Whole sentences, plus a new chunk where the topic seems to change.
    SEMANTIC = "semantic"


DEFAULT_STRATEGY = ChunkingStrategy.RECURSIVE
DEFAULT_CHUNK_SIZE_TOKENS = 512
DEFAULT_CHUNK_OVERLAP_TOKENS = 64
DEFAULT_METADATA_AWARE = True

# Smaller chunks carry too little meaning; bigger ones exceed what embedding models accept.
MIN_CHUNK_SIZE_TOKENS = 32
MAX_CHUNK_SIZE_TOKENS = 8192


@dataclass(frozen=True)
class ChunkingConfig:
    strategy: ChunkingStrategy = DEFAULT_STRATEGY
    chunk_size_tokens: int = DEFAULT_CHUNK_SIZE_TOKENS
    # Tokens at the end of one chunk that are repeated at the start of the next, so a sentence
    # cut by a chunk border is still found whole in one of them.
    chunk_overlap_tokens: int = DEFAULT_CHUNK_OVERLAP_TOKENS
    # Chunks never mix sections, and tables that fit are never split.
    metadata_aware: bool = DEFAULT_METADATA_AWARE

    def __post_init__(self) -> None:
        if not MIN_CHUNK_SIZE_TOKENS <= self.chunk_size_tokens <= MAX_CHUNK_SIZE_TOKENS:
            raise ValueError(
                f"chunk_size_tokens must be between {MIN_CHUNK_SIZE_TOKENS} "
                f"and {MAX_CHUNK_SIZE_TOKENS}"
            )
        if not 0 <= self.chunk_overlap_tokens < self.chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be at least 0 and below chunk_size_tokens")

    def describe(self, token_counter: str) -> dict[str, Any]:
        """Saved with a version's chunks: how exactly they were made."""
        return {
            "strategy": str(self.strategy),
            "chunk_size_tokens": self.chunk_size_tokens,
            "chunk_overlap_tokens": self.chunk_overlap_tokens,
            "metadata_aware": self.metadata_aware,
            "token_counter": token_counter,
        }
