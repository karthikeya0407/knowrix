"""Checking vectors before they are stored: right number, right size, usable values."""

import math
from collections.abc import Sequence

from app.embeddings.base import EmbeddingError


def validate_vectors(
    vectors: Sequence[Sequence[float]], expected_count: int, dimensions: int
) -> list[list[float]]:
    """Return the vectors scaled to length 1, or raise EmbeddingError.

    Length 1 makes cosine similarity a plain dot product and keeps every stored vector
    comparable. A vector of zeros, or one with NaN or infinity in it, has no direction and
    would break the search, so it is refused instead of stored.
    """
    if len(vectors) != expected_count:
        raise EmbeddingError(f"expected {expected_count} vectors, got {len(vectors)}")
    checked: list[list[float]] = []
    for position, vector in enumerate(vectors):
        if len(vector) != dimensions:
            raise EmbeddingError(
                f"vector {position} has {len(vector)} dimensions instead of {dimensions}"
            )
        values = [float(value) for value in vector]
        if not all(math.isfinite(value) for value in values):
            raise EmbeddingError(f"vector {position} contains NaN or infinity")
        length = math.sqrt(sum(value * value for value in values))
        if length == 0.0:
            raise EmbeddingError(f"vector {position} is all zeros")
        checked.append([value / length for value in values])
    return checked


def in_batches[T](items: Sequence[T], size: int) -> list[Sequence[T]]:
    """Split items into consecutive batches of at most `size` (the last may be smaller)."""
    if size < 1:
        raise ValueError("batch size must be at least 1")
    return [items[start : start + size] for start in range(0, len(items), size)]
