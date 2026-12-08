"""Text cleaning shared by every parser: one consistent form for all extracted text."""

import math
import re
import unicodedata
from collections import Counter

# Invisible characters that only get in the way: soft hyphen, zero-width spaces, byte order mark.
_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))
# A word broken over two lines with a hyphen: "exam-\nple" becomes "example" (only when the
# next line starts with a lowercase letter, so "Covid-\n19" and "Jean-\nPaul" stay as they are).
_HYPHENATED_LINE_BREAK = re.compile(r"([^\W\d_])-\n[^\S\n]*([^\W\d_])")
_SPACES = re.compile(r"[^\S\n]+")
_MANY_BLANK_LINES = re.compile(r"\n{3,}")
_PAGE_NUMBER = re.compile(
    r"^(?:page\s+)?[-–—]?\s*\d{1,5}\s*[-–—]?(?:\s*(?:of|/)\s*\d{1,5})?$", re.IGNORECASE
)
_DIGITS = re.compile(r"\d+")


def normalize_text(text: str) -> str:
    """Unicode NFKC (e.g. the "ﬁ" ligature becomes "fi"), invisible and control characters
    removed, hyphenated line breaks joined, spaces collapsed, at most one blank line in a row."""
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(char for char in text if char in "\n\t" or unicodedata.category(char)[0] != "C")
    text = _HYPHENATED_LINE_BREAK.sub(_join_hyphenated, text)
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return _MANY_BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def _join_hyphenated(match: re.Match[str]) -> str:
    before, after = match.group(1), match.group(2)
    return before + after if after.islower() else match.group(0)


def unwrap_lines(text: str) -> str:
    """Join the lines of one paragraph with spaces (PDF lines end where the page ended them)."""
    return " ".join(line for line in normalize_text(text).split("\n") if line)


def is_page_number(line: str) -> bool:
    """ "7", "- 7 -", "Page 7", "7 of 20" and "7/20" are page numbers, not content."""
    return bool(_PAGE_NUMBER.match(line.strip()))


def repeated_lines(pages: list[list[str]]) -> set[str]:
    """Lines that appear on at least half of the pages (at least 3): running headers and footers.

    Numbers are ignored when comparing, so "Report 2026 - page 3" matches on every page.
    Returns comparison keys; check a line with `line_key(line) in result`.
    """
    if len(pages) < 3:
        return set()
    counts = Counter(key for page in pages for key in {line_key(line) for line in page if line})
    needed = max(3, math.ceil(len(pages) / 2))
    return {key for key, count in counts.items() if count >= needed}


def line_key(line: str) -> str:
    """How lines are compared when looking for repeats: lowercase, numbers replaced by #."""
    return _DIGITS.sub("#", " ".join(line.lower().split()))
