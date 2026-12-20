"""Finding sentences, with simple rules and no language model.

A sentence ends at `.`, `!` or `?` followed by a space, unless the word before the full stop is
a known abbreviation ("e.g.", "Dr.") or a single capital letter (an initial, "J. Smith"), or
the next word starts with a lowercase letter. Blank lines and list items ("- ", "1. ") always
start a new sentence. Decimals such as "3.14" are never split, because no space follows the
full stop. Single line breaks inside a paragraph are not sentence ends: Markdown and text files
often wrap long lines.
"""

import re

from app.chunking.tokens import Span

# End punctuation, then optional closing quotes or brackets, then whitespace.
_END = re.compile(r"[.!?]+[\"'\u201d\u2019)\]]*(?=\s)")
_BLANK_LINE = re.compile(r"\n[^\S\n]*\n")
_LIST_ITEM = re.compile(r"\n(?=[^\S\n]*(?:[-*+\u2022]|\d{1,3}[.)])\s)")
_WORD_BEFORE = re.compile(r"([\w.]+)$")
_VISIBLE = re.compile(r"\S")
# Only this many characters before a full stop are searched for an abbreviation, so long
# texts are not searched from the start again at every full stop.
_LOOK_BACK = 40
_CLOSERS = "\"'\u201d\u2019)]"

ABBREVIATIONS = frozenset(
    {
        "al", "approx", "apr", "aug", "cf", "co", "corp", "dec", "dept", "dr", "e.g", "eg",
        "est", "etc", "feb", "fig", "figs", "i.e", "ie", "inc", "jan", "jr", "jul", "jun",
        "ltd", "mar", "mr", "mrs", "ms", "no", "nos", "nov", "oct", "p", "pp", "prof", "sep",
        "sept", "sr", "st", "vol", "vs",
    }
)  # fmt: skip


def split_sentences(text: str) -> list[Span]:
    """The sentences of a text as (start, end) positions, without surrounding whitespace."""
    cuts = {match.start() for match in _BLANK_LINE.finditer(text)}
    cuts.update(match.start() for match in _LIST_ITEM.finditer(text))
    for match in _END.finditer(text):
        if _is_sentence_end(text, match):
            cuts.add(match.end())

    spans: list[Span] = []
    start = 0
    for cut in [*sorted(cuts), len(text)]:
        span = strip_span(text, start, cut)
        if span is not None:
            spans.append(span)
        start = cut
    return spans


def strip_span(text: str, start: int, end: int) -> Span | None:
    """The span without whitespace at either end; None if nothing else is left."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (start, end) if start < end else None


def _is_sentence_end(text: str, match: re.Match[str]) -> bool:
    following = _VISIBLE.search(text, match.end())
    if following is not None and following.group().islower():
        return False
    if match.group().rstrip(_CLOSERS) != ".":
        return True  # "!", "?" and "..." always end a sentence
    before = _WORD_BEFORE.search(text, max(0, match.start() - _LOOK_BACK), match.start())
    if before is None:
        return True
    word = before.group(1).strip(".")
    is_initial = len(word) == 1 and word.isupper()
    return not (is_initial or word.lower() in ABBREVIATIONS)
