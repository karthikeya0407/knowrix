"""Word (.docx) parser (python-docx): paragraphs, headings and tables in reading order.

A DOCX file is a ZIP archive. Before it is opened, its list of contents is checked, so a
"ZIP bomb" (a small file that would expand to gigabytes) is refused without expanding it.
Page headers and footers are stored separately in a DOCX file and are not read.
"""

import io
import logging
import zipfile

import docx
from docx.document import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.ingestion.cleaning import normalize_text
from app.ingestion.results import Block, CorruptFileError, DocumentTooLargeError, ParsedDocument
from app.models import BlockKind

logger = logging.getLogger(__name__)

# Limits checked before anything is expanded.
MAX_EXPANDED_BYTES = 200 * 1024 * 1024
MAX_ZIP_ENTRIES = 5000

DAMAGED = "The file is damaged or is not a valid Word document."


def parse_docx(
    data: bytes,
    max_expanded_bytes: int = MAX_EXPANDED_BYTES,
    max_entries: int = MAX_ZIP_ENTRIES,
) -> ParsedDocument:
    """Read a Word document. Raises CorruptFileError or DocumentTooLargeError."""
    _check_archive(data, max_expanded_bytes, max_entries)
    try:
        document = docx.Document(io.BytesIO(data))
        blocks = _blocks(document)
        metadata = _metadata(document)
    except Exception as exc:
        # Untrusted input can make a parser fail in many ways; all of them mean "damaged".
        logger.info("unreadable DOCX", extra={"error_type": type(exc).__name__})
        raise CorruptFileError(DAMAGED) from None
    return ParsedDocument(blocks=blocks, metadata=metadata)


def _check_archive(data: bytes, max_expanded_bytes: int, max_entries: int) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile:
        raise CorruptFileError(DAMAGED) from None
    if len(entries) > max_entries:
        raise DocumentTooLargeError("The Word document contains too many parts.")
    if sum(entry.file_size for entry in entries) > max_expanded_bytes:
        raise DocumentTooLargeError("The Word document expands to more data than allowed.")


def _blocks(document: WordDocument) -> list[Block]:
    blocks: list[Block] = []
    section: str | None = None
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            text = normalize_text(item.text)
            if not text:
                continue
            if _is_heading(item) or _looks_like_heading(item, text):
                section = text[:500]
                blocks.append(Block(BlockKind.HEADING, text, None, section))
            else:
                blocks.append(Block(BlockKind.PARAGRAPH, text, None, section))
        elif isinstance(item, Table):
            rows = _table_rows(item)
            if rows:
                blocks.append(Block(BlockKind.TABLE, "\n".join(rows), None, section))
    return blocks


def _is_heading(paragraph: Paragraph) -> bool:
    name = (paragraph.style.name if paragraph.style is not None else "") or ""
    return name.startswith("Heading") or name == "Title"


# Headings typed by hand (common in résumés and short reports): a short line that is all bold
# or ALL CAPITALS, not a sentence and not a list item. Without this such a document is one
# undivided section, its pieces mix several topics, and a short question about one of them
# scores too low to be answered (KNOWN_ISSUES KI-099).
MAX_HEADING_WORDS = 10
MAX_HEADING_CHARACTERS = 80
SENTENCE_ENDINGS = (".", "!", "?", ";", ",")


def _looks_like_heading(paragraph: Paragraph, text: str) -> bool:
    if "\n" in text or len(text) > MAX_HEADING_CHARACTERS or text.endswith(SENTENCE_ENDINGS):
        return False
    if len(text.split()) > MAX_HEADING_WORDS or not any(c.isalpha() for c in text):
        return False
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    if "List" in style:
        return False
    letters = [c for c in text if c.isalpha()]
    if len(letters) >= 3 and all(c.isupper() for c in letters):
        return True
    runs = [run for run in paragraph.runs if run.text.strip()]
    return bool(runs) and all(_is_bold(run, paragraph) for run in runs)


def _is_bold(run, paragraph: Paragraph) -> bool:
    """Bold as Word shows it: set on the run, else by its character style, else by the
    paragraph's style."""
    if run.bold is not None:
        return run.bold
    for style in (run.style, paragraph.style):
        if style is not None and style.font is not None and style.font.bold is not None:
            return style.font.bold
    return False


def _table_rows(table: Table) -> list[str]:
    rows = []
    for row in table.rows:
        cells = []
        previous = None
        for cell in row.cells:
            # A merged cell is listed once per column it covers, always as the same cell
            # element: keep it once. Two separate cells with the same text are both kept.
            if previous is not None and cell._tc is previous._tc:
                continue
            previous = cell
            cells.append(" ".join(normalize_text(cell.text).split()))
        if any(cells):
            rows.append(" | ".join(cells))
    return rows


def _metadata(document: WordDocument) -> dict[str, str]:
    properties = document.core_properties
    found = {}
    for name, value in (("title", properties.title), ("author", properties.author)):
        if value and (value := normalize_text(value)):
            found[name] = value[:500]
    if properties.created is not None:
        found["created"] = properties.created.isoformat()
    return found
