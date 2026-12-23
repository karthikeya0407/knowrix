"""Builds small, real PDF files in memory for tests, so no test depends on files on disk.

Only what the tests need: text lines at chosen positions and font sizes, ruled table grids,
document information (title, author), and a fake password lock.
"""

from dataclasses import dataclass, field

PAGE_WIDTH = 612
PAGE_HEIGHT = 792


@dataclass
class Text:
    text: str
    x: float
    y: float  # from the bottom of the page, as PDF counts
    size: float = 12
    bold: bool = False


@dataclass
class Grid:
    """A table with ruled lines: `rows` of cell texts, drawn from the top-left corner (x, y)."""

    rows: list[list[str]]
    x: float = 72
    y: float = 600
    cell_width: float = 120
    row_height: float = 24


@dataclass
class Page:
    items: list[Text | Grid] = field(default_factory=list)


def make_pdf(
    pages: list[Page],
    title: str | None = None,
    author: str | None = None,
    encrypted: bool = False,
) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")  # filled in at the end
    pages_ref = add(b"")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    page_refs = []
    for page in pages:
        stream = _content(page)
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page_refs.append(
            add(
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] "
                b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                % (pages_ref, PAGE_WIDTH, PAGE_HEIGHT, font, bold, content)
            )
        )
    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_ref
    kids = b" ".join(b"%d 0 R" % ref for ref in page_refs)
    objects[pages_ref - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(page_refs))

    trailer = b"/Root %d 0 R" % catalog
    if title or author:
        info = b"".join(
            b"/%s (%s) " % (key, _escape(value).encode("latin-1"))
            for key, value in ((b"Title", title), (b"Author", author))
            if value
        )
        trailer += b" /Info %d 0 R" % add(b"<< " + info + b">>")
    if encrypted:
        # A standard password lock whose check values match no password: readers must refuse it.
        lock = add(
            b"<< /Filter /Standard /V 1 /R 2 /P -4 /O <%s> /U <%s> >>" % (b"11" * 32, b"22" * 32)
        )
        trailer += b" /Encrypt %d 0 R /ID [<%s> <%s>]" % (lock, b"33" * 16, b"33" * 16)

    out = b"%PDF-1.7\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d %s >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        trailer,
        xref,
    )
    return out


def _content(page: Page) -> bytes:
    parts = []
    for item in page.items:
        if isinstance(item, Text):
            parts.append(
                f"BT /{'F2' if item.bold else 'F1'} {item.size:g} Tf {item.x:g} {item.y:g} Td "
                f"({_escape(item.text)}) Tj ET"
            )
        else:
            parts.append(_grid(item))
    return "\n".join(parts).encode("latin-1")


def _grid(grid: Grid) -> str:
    columns = max(len(row) for row in grid.rows)
    width = columns * grid.cell_width
    height = len(grid.rows) * grid.row_height
    lines = []
    for r in range(len(grid.rows) + 1):
        y = grid.y - r * grid.row_height
        lines.append(f"{grid.x:g} {y:g} m {grid.x + width:g} {y:g} l S")
    for c in range(columns + 1):
        x = grid.x + c * grid.cell_width
        lines.append(f"{x:g} {grid.y:g} m {x:g} {grid.y - height:g} l S")
    for r, row in enumerate(grid.rows):
        for c, cell in enumerate(row):
            x = grid.x + c * grid.cell_width + 6
            y = grid.y - (r + 1) * grid.row_height + 8
            lines.append(f"BT /F1 10 Tf {x:g} {y:g} Td ({_escape(cell)}) Tj ET")
    return "\n".join(lines)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
