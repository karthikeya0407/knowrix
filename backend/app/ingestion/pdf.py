"""PDF parser (pdfplumber): text in reading order, tables, headings found by font size, and
running headers, footers and page numbers removed. Pages without text are reported (OCR is
not available yet), never guessed."""

import io
import logging
import re
import statistics
from dataclasses import dataclass
from typing import Any

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException

from app.ingestion.cleaning import (
    is_page_number,
    line_key,
    normalize_text,
    repeated_lines,
    unwrap_lines,
)
from app.ingestion.results import (
    Block,
    CorruptFileError,
    DocumentTooLargeError,
    EncryptedFileError,
    ParsedDocument,
)
from app.models import BlockKind

logger = logging.getLogger(__name__)

# Headers and footers live in the top and bottom 10% of a page.
MARGIN_SHARE = 0.10
# A short line in a font at least 15% bigger than the page's usual text is a heading.
HEADING_SIZE_RATIO = 1.15
MAX_HEADING_LENGTH = 150
# A vertical gap bigger than 1.5 lines starts a new paragraph.
PARAGRAPH_GAP_RATIO = 1.5

DAMAGED = "The file is damaged or is not a valid PDF."
LOCKED = "The PDF is password-protected. Upload a copy without a password."


@dataclass
class _Line:
    text: str
    top: float
    bottom: float
    size: float
    in_margin: bool
    # Every letter in a bold font (by the font's name, e.g. "Calibri-Bold").
    bold: bool = False


@dataclass
class _Table:
    rows: list[str]
    top: float


def parse_pdf(data: bytes, max_pages: int) -> ParsedDocument:
    """Read a PDF. Raises CorruptFileError, EncryptedFileError or DocumentTooLargeError."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > max_pages:
                raise DocumentTooLargeError(
                    f"The PDF has {len(pdf.pages)} pages; the limit is {max_pages}."
                )
            metadata = _metadata(pdf.metadata)
            pages = [_read_page(page) for page in pdf.pages]
    except PdfminerException as exc:
        cause = exc.args[0] if exc.args else exc
        if isinstance(cause, PDFEncryptionError):
            raise EncryptedFileError(LOCKED) from None
        logger.info("unreadable PDF", extra={"error_type": type(cause).__name__})
        raise CorruptFileError(DAMAGED) from None
    except (DocumentTooLargeError, EncryptedFileError):
        raise
    except Exception as exc:
        # Untrusted input can make a parser fail in many ways; all of them mean "damaged".
        logger.info("unreadable PDF", extra={"error_type": type(exc).__name__})
        raise CorruptFileError(DAMAGED) from None

    return _build(pages, metadata)


def _read_page(page: Page) -> tuple[list[_Line], list[_Table]]:
    tables = page.find_tables()
    boxes = [table.bbox for table in tables]

    def outside_tables(obj: dict[str, Any]) -> bool:
        if obj.get("object_type") != "char":
            return True
        return not any(
            x0 <= obj["x0"] and obj["x1"] <= x1 and top <= obj["top"] and obj["bottom"] <= bottom
            for x0, top, x1, bottom in boxes
        )

    margin = float(page.height) * MARGIN_SHARE
    lines = []
    for raw in page.filter(outside_tables).extract_text_lines():
        text = normalize_text(raw["text"])
        if not text:
            continue
        sizes = [char["size"] for char in raw.get("chars", []) if char.get("size")]
        fonts = [
            str(char.get("fontname", ""))
            for char in raw.get("chars", [])
            if str(char.get("text", "")).strip()
        ]
        lines.append(
            _Line(
                text=text,
                top=float(raw["top"]),
                bottom=float(raw["bottom"]),
                size=statistics.median(sizes) if sizes else 0.0,
                in_margin=raw["top"] < margin or raw["bottom"] > float(page.height) - margin,
                bold=bool(fonts) and all(_BOLD.search(font) for font in fonts),
            )
        )
    table_rows = []
    for table in tables:
        rows = [
            " | ".join(normalize_text(cell or "") for cell in row)
            for row in table.extract()
            if any(cell and cell.strip() for cell in row)
        ]
        if rows:
            table_rows.append(_Table(rows=rows, top=float(table.bbox[1])))
    return lines, table_rows


def _build(
    pages: list[tuple[list[_Line], list[_Table]]], metadata: dict[str, str]
) -> ParsedDocument:
    # Lines in the margins that repeat on many pages are running headers and footers.
    repeated = repeated_lines(
        [[line.text for line in lines if line.in_margin] for lines, _ in pages]
    )
    body_sizes = [
        line.size for lines, _ in pages for line in lines if line.size and not line.in_margin
    ]
    body_size = statistics.median(body_sizes) if body_sizes else 0.0

    blocks: list[Block] = []
    pages_without_text = []
    section: str | None = None
    removed_headers = 0
    for number, (lines, tables) in enumerate(pages, start=1):
        kept = []
        for line in lines:
            if line.in_margin and (line_key(line.text) in repeated or is_page_number(line.text)):
                removed_headers += 1
            else:
                kept.append(line)
        if not kept and not tables:
            pages_without_text.append(number)
            continue

        # Lines and tables in the order they appear from top to bottom; None ends the page.
        items: list[_Line | _Table] = sorted([*kept, *tables], key=lambda item: item.top)
        paragraph: list[_Line] = []
        for item in [*items, None]:
            ends_paragraph = (
                item is None
                or isinstance(item, _Table)
                or _is_heading(item, body_size)
                or (bool(paragraph) and _starts_new_paragraph(paragraph[-1], item))
            )
            if paragraph and ends_paragraph:
                text = unwrap_lines("\n".join(line.text for line in paragraph))
                blocks.append(Block(BlockKind.PARAGRAPH, text, number, section))
                paragraph = []
            if item is None:
                break
            if isinstance(item, _Table):
                blocks.append(Block(BlockKind.TABLE, "\n".join(item.rows), number, section))
            elif _is_heading(item, body_size):
                section = item.text[:500]
                blocks.append(Block(BlockKind.HEADING, item.text, number, section))
            else:
                paragraph.append(item)

    metadata["removed_header_footer_lines"] = removed_headers
    return ParsedDocument(
        blocks=blocks,
        metadata=metadata,
        page_count=len(pages),
        pages_without_text=pages_without_text,
    )


def _is_heading(line: _Line, body_size: float) -> bool:
    bigger = (
        body_size > 0
        and line.size >= body_size * HEADING_SIZE_RATIO
        and len(line.text) <= MAX_HEADING_LENGTH
    )
    return bigger or _looks_like_heading(line, body_size)


# Headings typed in the body font (common in résumés): a short line that is all bold or ALL
# CAPITALS and not a sentence, as for Word files (KNOWN_ISSUES KI-099).
_BOLD = re.compile(r"bold|black|heavy|semibold", re.IGNORECASE)
MAX_TYPED_HEADING_WORDS = 10
MAX_TYPED_HEADING_CHARACTERS = 80


def _looks_like_heading(line: _Line, body_size: float) -> bool:
    text = line.text
    if len(text) > MAX_TYPED_HEADING_CHARACTERS or len(text.split()) > MAX_TYPED_HEADING_WORDS:
        return False
    if text.endswith((".", "!", "?", ";", ",")) or (body_size and line.size < body_size * 0.95):
        return False
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 3:
        return False
    return line.bold or all(c.isupper() for c in letters)


def _starts_new_paragraph(previous: _Line, line: _Line) -> bool:
    height = max(previous.bottom - previous.top, 1.0)
    return (
        line.top - previous.bottom > height * (PARAGRAPH_GAP_RATIO - 1)
        or line.size != previous.size
    )


def _metadata(raw: dict[str, Any]) -> dict[str, str]:
    """Title, author and creation date, when the PDF has them, as plain text."""
    found = {}
    for key, name in (("Title", "title"), ("Author", "author"), ("CreationDate", "created")):
        value = raw.get(key)
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="ignore")
        if isinstance(value, str) and (value := normalize_text(value)):
            found[name] = value[:500]
    return found
