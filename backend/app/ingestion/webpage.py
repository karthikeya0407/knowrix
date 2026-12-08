"""HTML parser (Beautiful Soup with Python's own html.parser): visible text only.

Scripts, styles, forms, page navigation, headers, footers and side bars are removed, so site
menus and buttons do not end up in the document's text. Headings, paragraphs, list items and
tables become blocks.
"""

from bs4 import BeautifulSoup, NavigableString, Tag

from app.ingestion.cleaning import normalize_text, unwrap_lines
from app.ingestion.results import Block, ParsedDocument
from app.models import BlockKind

# Never part of the readable content. The title is read into the metadata first; it is listed
# here too because pages without a <head> have it in the body.
REMOVED_TAGS = [
    "head",
    "title",
    "script",
    "style",
    "noscript",
    "template",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "iframe",
    "svg",
    "canvas",
    "button",
    "select",
]
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Tags that start a new block. Everything else (b, i, a, span, ...) is part of the text around it.
BLOCK_TAGS = {
    "p",
    "li",
    "pre",
    "blockquote",
    "dd",
    "dt",
    "figcaption",
    "address",
    "div",
    "section",
    "article",
    "main",
    "body",
    "ul",
    "ol",
    "dl",
    "figure",
    "details",
    "summary",
    "center",
    "fieldset",
    "hr",
}


def parse_html(text: str) -> ParsedDocument:
    """Read an HTML page. Badly formed HTML is still read as well as possible."""
    soup = BeautifulSoup(text, "html.parser")
    metadata = _metadata(soup)
    for tag in soup.find_all(REMOVED_TAGS):
        tag.decompose()

    reader = _Reader()
    reader.visit(soup.body or soup)
    reader.flush()
    if "title" not in metadata:
        first_heading = next((b for b in reader.blocks if b.kind == BlockKind.HEADING), None)
        if first_heading is not None:
            metadata["title"] = first_heading.text[:500]
    return ParsedDocument(blocks=reader.blocks, metadata=metadata)


class _Reader:
    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.section: str | None = None
        self.buffer: list[str] = []

    def visit(self, element: Tag) -> None:
        for child in element.children:
            if isinstance(child, NavigableString):
                # Comments, <!DOCTYPE> and similar are subclasses; only plain text counts.
                if type(child) is NavigableString:
                    self.buffer.append(str(child))
            elif isinstance(child, Tag):
                self._visit_tag(child)

    def _visit_tag(self, tag: Tag) -> None:
        if tag.name in HEADINGS:
            self.flush()
            text = unwrap_lines(tag.get_text(" "))
            if text:
                self.section = text[:500]
                self.blocks.append(Block(BlockKind.HEADING, text, None, self.section))
        elif tag.name == "table":
            self.flush()
            rows = _table_rows(tag)
            if rows:
                self.blocks.append(Block(BlockKind.TABLE, "\n".join(rows), None, self.section))
        elif tag.name == "br":
            self.buffer.append("\n")
        elif tag.name in BLOCK_TAGS:
            self.flush()
            self.visit(tag)
            self.flush()
        else:
            self.visit(tag)

    def flush(self) -> None:
        text = unwrap_lines(" ".join(self.buffer))
        self.buffer.clear()
        if text:
            self.blocks.append(Block(BlockKind.PARAGRAPH, text, None, self.section))


def _table_rows(table: Tag) -> list[str]:
    rows = []
    for row in table.find_all("tr"):
        cells = [" ".join(cell.get_text(" ").split()) for cell in row.find_all(["th", "td"])]
        if any(cells):
            rows.append(normalize_text(" | ".join(cells)))
    return rows


def _metadata(soup: BeautifulSoup) -> dict[str, str]:
    found = {}
    if soup.title is not None and (title := unwrap_lines(soup.title.get_text())):
        found["title"] = title[:500]
    author = soup.find("meta", attrs={"name": "author"})
    if isinstance(author, Tag) and isinstance(author.get("content"), str):
        if value := unwrap_lines(author["content"]):
            found["author"] = value[:500]
    return found
