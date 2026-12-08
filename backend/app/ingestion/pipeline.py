"""From uploaded bytes to clean, positioned text blocks: pick the parser, check the result,
and add the metadata that every format shares."""

import hashlib
from dataclasses import dataclass
from typing import Any

from app.core.files import DOCX, HTML, MARKDOWN, PDF, TEXT
from app.ingestion.pdf import parse_pdf
from app.ingestion.plain_text import parse_markdown, parse_text
from app.ingestion.results import (
    Block,
    CorruptFileError,
    IngestionError,
    NeedsOcrError,
    NoTextFoundError,
    ParsedDocument,
)
from app.ingestion.webpage import parse_html
from app.ingestion.word import parse_docx

# Blocks are joined with a blank line to form the version's whole text.
BLOCK_SEPARATOR = "\n\n"

NEEDS_OCR = (
    "No text was found: the PDF seems to be scanned (pictures of pages). "
    "Reading scanned PDFs (OCR) is not available yet."
)


@dataclass
class PositionedBlock:
    block: Block
    start_char: int
    end_char: int


@dataclass
class ExtractedDocument:
    blocks: list[PositionedBlock]
    # SHA-256 of the whole cleaned text: the same text from a different file has the same hash.
    text_hash: str
    page_count: int | None
    metadata: dict[str, Any]


def extract_document(data: bytes, content_type: str, max_pages: int) -> ExtractedDocument:
    """Parse a file of a checked type. Raises an IngestionError that explains the problem.

    CPU-heavy for big files: call it in a worker thread, never directly on the event loop.
    """
    parsed = _parse(data, content_type, max_pages)
    blocks = [block for block in parsed.blocks if block.text.strip()]
    if not blocks:
        if parsed.page_count and len(parsed.pages_without_text) == parsed.page_count:
            raise NeedsOcrError(NEEDS_OCR)
        raise NoTextFoundError("The document contains no text.")

    positioned = []
    start = 0
    for block in blocks:
        end = start + len(block.text)
        positioned.append(PositionedBlock(block, start, end))
        start = end + len(BLOCK_SEPARATOR)
    full_text = BLOCK_SEPARATOR.join(block.text for block in blocks)

    metadata: dict[str, Any] = {
        **parsed.metadata,
        "block_count": len(blocks),
        "char_count": len(full_text),
        "word_count": len(full_text.split()),
    }
    if parsed.pages_without_text:
        # Some pages are pictures only: their text is missing until OCR exists.
        metadata["pages_without_text"] = parsed.pages_without_text
        metadata["needs_ocr"] = True
    return ExtractedDocument(
        blocks=positioned,
        text_hash=hashlib.sha256(full_text.encode("utf-8")).hexdigest(),
        page_count=parsed.page_count,
        metadata=metadata,
    )


def _parse(data: bytes, content_type: str, max_pages: int) -> ParsedDocument:
    if content_type == PDF:
        return parse_pdf(data, max_pages)
    if content_type == DOCX:
        return parse_docx(data)
    if content_type in (TEXT, MARKDOWN, HTML):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise CorruptFileError("The file is not valid UTF-8 text.") from None
        if content_type == HTML:
            return parse_html(text)
        return parse_markdown(text) if content_type == MARKDOWN else parse_text(text)
    raise IngestionError("This file type cannot be read.")
