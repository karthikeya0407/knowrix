"""Counting tokens: the units that embedding models and language models measure text in.

Chunk sizes are given in tokens because models limit their input in tokens, not characters.
The exact count depends on the model's own tokenizer, which is chosen in Phase 7. Until then
`ApproximateTokenCounter` is used: no library, the same result on every machine.
"""

import re
from typing import Protocol

# A token's position in a text: text[start:end].
Span = tuple[int, int]

# A run of letters, a run of digits, or any other single visible character.
_PIECES = re.compile(r"[^\W\d_]+|\d+|\S")

LETTERS_PER_TOKEN = 6
DIGITS_PER_TOKEN = 3


class TokenCounter(Protocol):
    # Saved with the chunks, so it is known later how their sizes were counted.
    name: str

    def tokenize(self, text: str) -> list[Span]: ...

    def count(self, text: str) -> int: ...


class ApproximateTokenCounter:
    """Splits text the way subword tokenizers roughly do.

    - English words: one token per 6 letters ("the" = 1, "chunking" = 2).
    - Numbers: one token per 3 digits.
    - Every punctuation mark or symbol: one token.
    - Letters outside ASCII (accents, other scripts): one token each, because subword
      tokenizers usually need more tokens for them.

    How close this is to a real tokenizer has not been measured yet (Phase 7). Spaces are never
    part of a token, so cutting text between tokens never splits a token in two.
    """

    name = "approximate-v1"

    def tokenize(self, text: str) -> list[Span]:
        spans: list[Span] = []
        for match in _PIECES.finditer(text):
            start, end = match.span()
            piece = match.group()
            if piece.isdigit():
                step = DIGITS_PER_TOKEN
            elif piece.isascii() and piece.isalpha():
                step = LETTERS_PER_TOKEN
            else:
                step = 1
            spans.extend((index, min(index + step, end)) for index in range(start, end, step))
        return spans

    def count(self, text: str) -> int:
        return len(self.tokenize(text))
