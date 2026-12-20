"""Turning text into vectors, so that the semantic strategy can see where the topic changes.

`HashingEmbedder` is a stand-in until a real embedding model is chosen in Phase 7. It only
notices shared words (after dropping very common ones): two sentences about the same thing
in different words look unrelated to it. It needs no library or download and always gives
the same result, which keeps the chunking tests exact.
"""

import math
import re
import zlib
from typing import Protocol

_WORDS = re.compile(r"[^\W\d_]{3,}")

STOP_WORDS = frozenset(
    {
        "about", "after", "all", "also", "and", "any", "are", "because", "been", "before",
        "but", "can", "could", "does", "each", "for", "from", "had", "has", "have", "her",
        "his", "how", "into", "its", "may", "more", "most", "not", "now", "one", "only",
        "other", "our", "out", "she", "should", "some", "such", "than", "that", "the",
        "their", "them", "then", "there", "these", "they", "this", "those", "through", "too",
        "two", "very", "was", "were", "what", "when", "where", "which", "while", "who",
        "will", "with", "would", "you", "your",
    }
)  # fmt: skip


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """Counts each remaining word in one of `dimensions` slots (chosen by a hash of the word),
    then scales the vector to length 1."""

    name = "hashing-v1"

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in _WORDS.findall(text.lower()):
            if word in STOP_WORDS:
                continue
            hashed = zlib.crc32(word.encode("utf-8"))
            # A second bit of the hash decides the sign, so unrelated words cancel out on
            # average instead of always adding up.
            vector[hashed % self.dimensions] += 1.0 if hashed & (1 << 16) else -1.0
        length = math.sqrt(sum(value * value for value in vector))
        return [value / length for value in vector] if length else vector


def cosine_similarity(first: list[float], second: list[float]) -> float:
    """1.0 for the same direction, 0.0 for nothing in common (or an empty vector)."""
    dot = sum(a * b for a, b in zip(first, second, strict=True))
    lengths = math.sqrt(sum(a * a for a in first)) * math.sqrt(sum(b * b for b in second))
    return dot / lengths if lengths else 0.0
