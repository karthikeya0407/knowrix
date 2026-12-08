"""Plain text and Markdown parsers. No library is needed: both are already text.

Text files are split into paragraphs at blank lines. Markdown also gives headings (`# Title`
and underlined titles), tables (`| a | b |`) and code blocks (kept line by line).
"""

import re

from app.ingestion.cleaning import normalize_text
from app.ingestion.results import Block, ParsedDocument
from app.models import BlockKind

_ATX_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_SETEXT_UNDERLINE = re.compile(r"^(=+|-+)\s*$")
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_FENCE = re.compile(r"^(```|~~~)")


def parse_text(text: str) -> ParsedDocument:
    """Paragraphs are separated by blank lines; line breaks inside a paragraph are kept."""
    paragraphs = normalize_text(text).split("\n\n")
    return ParsedDocument(
        blocks=[Block(BlockKind.PARAGRAPH, p.strip()) for p in paragraphs if p.strip()]
    )


def parse_markdown(text: str) -> ParsedDocument:
    lines = normalize_text(text).split("\n")
    blocks: list[Block] = []
    section: str | None = None
    paragraph: list[str] = []
    table: list[str] = []

    def flush() -> None:
        if paragraph:
            content = _plain("\n".join(paragraph))
            if content:
                blocks.append(Block(BlockKind.PARAGRAPH, content, None, section))
            paragraph.clear()
        if table:
            blocks.append(Block(BlockKind.TABLE, "\n".join(table), None, section))
            table.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if _FENCE.match(line):
            flush()
            code, index = _code_block(lines, index)
            if code:
                blocks.append(Block(BlockKind.PARAGRAPH, code, None, section))
            continue
        heading = _ATX_HEADING.match(line)
        if heading is None and line and not paragraph and _SETEXT_UNDERLINE.match(following):
            heading_text, index = line, index + 1
        else:
            heading_text = heading.group(2) if heading else None
        if heading_text is None and not paragraph and _SETEXT_UNDERLINE.match(line):
            # A line of dashes on its own is a horizontal rule: it separates, it is not text.
            flush()
        elif heading_text is not None:
            flush()
            section = _plain(heading_text)[:500]
            if section:
                blocks.append(Block(BlockKind.HEADING, section, None, section))
        elif line.startswith("|"):
            if paragraph:
                flush()
            if not _TABLE_SEPARATOR.match(line):
                cells = [_plain(cell) for cell in line.strip().strip("|").split("|")]
                table.append(" | ".join(cells))
        elif not line:
            flush()
        else:
            if table:
                flush()
            paragraph.append(line)
        index += 1
    flush()

    metadata = {}
    first_heading = next((b for b in blocks if b.kind == BlockKind.HEADING), None)
    if first_heading is not None:
        metadata["title"] = first_heading.text
    return ParsedDocument(blocks=blocks, metadata=metadata)


def _code_block(lines: list[str], start: int) -> tuple[str, int]:
    """The lines between two code fences, unchanged; and the index after the closing fence."""
    fence = lines[start][:3]
    end = start + 1
    while end < len(lines) and not lines[end].startswith(fence):
        end += 1
    return "\n".join(lines[start + 1 : end]).strip(), end + 1


def _plain(text: str) -> str:
    """Markdown links and images become their text; the rest stays as written."""
    text = _IMAGE.sub(r"\1", text)
    return _LINK.sub(r"\1", text).strip()
