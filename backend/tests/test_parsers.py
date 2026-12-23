"""The parsers and the pipeline, on documents built in memory. No database is needed."""

import hashlib
import io

import docx
import pytest

from app.core.files import DOCX, HTML, MARKDOWN, PDF, TEXT
from app.ingestion.pipeline import BLOCK_SEPARATOR, extract_document
from app.ingestion.results import (
    CorruptFileError,
    DocumentTooLargeError,
    EncryptedFileError,
    IngestionError,
    NeedsOcrError,
    NoTextFoundError,
)
from app.ingestion.word import parse_docx
from app.models import BlockKind
from tests.pdf_factory import Grid, Page, Text, make_pdf

MAX_PAGES = 100


def _report_pdf() -> bytes:
    """Four pages with a running header and page numbers; page 3 has no text of its own."""
    pages = []
    for number in range(1, 5):
        items: list[Text | Grid] = [
            Text("ACME Annual Report 2026", 72, 760, size=9),
            Text(f"Page {number} of 4", 280, 30, size=9),
        ]
        if number == 1:
            items += [
                Text("Introduction", 72, 700, size=18),
                Text("Knowrix reads docu-", 72, 670),
                Text("ments and answers questions.", 72, 654),
                Text("A second paragraph starts here.", 72, 620),
                Grid([["Name", "Score"], ["Ada", "91"], ["Alan", "87"]], y=560),
                Text("Text below the table.", 72, 460),
            ]
        elif number != 3:
            items.append(Text(f"Body text on page {number}.", 72, 700))
        pages.append(Page(items))
    return make_pdf(pages, title="Annual Report", author="Ada")


def _kinds_and_texts(data: bytes, content_type: str) -> list[tuple[str, str]]:
    extracted = extract_document(data, content_type, MAX_PAGES)
    return [(p.block.kind.value, p.block.text) for p in extracted.blocks]


# --- PDF ---------------------------------------------------------------------------------


def test_pdf_text_is_read_in_order_with_headings_paragraphs_and_tables() -> None:
    assert _kinds_and_texts(_report_pdf(), PDF) == [
        ("heading", "Introduction"),
        ("paragraph", "Knowrix reads documents and answers questions."),
        ("paragraph", "A second paragraph starts here."),
        ("table", "Name | Score\nAda | 91\nAlan | 87"),
        ("paragraph", "Text below the table."),
        ("paragraph", "Body text on page 2."),
        ("paragraph", "Body text on page 4."),
    ]


def test_pdf_blocks_remember_their_page_and_section() -> None:
    blocks = extract_document(_report_pdf(), PDF, MAX_PAGES).blocks

    assert [p.block.page_number for p in blocks] == [1, 1, 1, 1, 1, 2, 4]
    assert {p.block.section for p in blocks} == {"Introduction"}


def test_pdf_running_headers_and_page_numbers_are_removed() -> None:
    extracted = extract_document(_report_pdf(), PDF, MAX_PAGES)
    text = " ".join(p.block.text for p in extracted.blocks)

    assert "ACME" not in text
    assert "of 4" not in text
    assert extracted.metadata["removed_header_footer_lines"] == 8


def test_pdf_metadata_and_pages_without_text() -> None:
    extracted = extract_document(_report_pdf(), PDF, MAX_PAGES)

    assert extracted.page_count == 4
    assert extracted.metadata["title"] == "Annual Report"
    assert extracted.metadata["author"] == "Ada"
    # Page 3 only had a header and footer: it is probably a scanned picture.
    assert extracted.metadata["pages_without_text"] == [3]
    assert extracted.metadata["needs_ocr"] is True


def test_pdf_without_any_text_needs_ocr() -> None:
    with pytest.raises(NeedsOcrError) as error:
        extract_document(make_pdf([Page(), Page()]), PDF, MAX_PAGES)

    assert error.value.code == "needs_ocr"
    assert "scanned" in error.value.message


def test_password_protected_pdf_is_refused() -> None:
    data = make_pdf([Page([Text("secret", 72, 700)])], encrypted=True)

    with pytest.raises(EncryptedFileError) as error:
        extract_document(data, PDF, MAX_PAGES)

    assert "password" in error.value.message


@pytest.mark.parametrize("data", [b"%PDF-1.7\nnot really a pdf", b"%PDF-1.7\n" + bytes(range(256))])
def test_damaged_pdf_is_refused(data: bytes) -> None:
    with pytest.raises(CorruptFileError):
        extract_document(data, PDF, MAX_PAGES)


def test_pdf_with_too_many_pages_is_refused() -> None:
    data = make_pdf([Page([Text("page", 72, 700)]) for _ in range(3)])

    with pytest.raises(DocumentTooLargeError) as error:
        extract_document(data, PDF, max_pages=2)

    assert "3 pages" in error.value.message


def test_pdf_headings_typed_in_the_body_font_are_recognised() -> None:
    """KI-099: a résumé's bold or capital section titles, same size as the text, start sections;
    an ordinary bold sentence does not."""
    pdf = make_pdf(
        [
            Page(
                [
                    Text("Summary", 72, 720, bold=True),
                    Text("Engineer who builds search systems for documents and answers.", 72, 700),
                    Text("PROJECTS", 72, 660),
                    Text("Built a retrieval system with hybrid search and reranking.", 72, 640),
                    Text("A bold sentence that ends here.", 72, 600, bold=True),
                ]
            )
        ]
    )
    kinds = _kinds_and_texts(pdf, PDF)
    assert kinds[0] == ("heading", "Summary")
    assert ("heading", "PROJECTS") in kinds
    assert ("heading", "A bold sentence that ends here.") not in kinds


# --- Word --------------------------------------------------------------------------------


def _word_file() -> bytes:
    document = docx.Document()
    document.core_properties.title = "Handbook"
    document.core_properties.author = "Grace"
    document.sections[0].header.paragraphs[0].text = "Company confidential"
    document.add_heading("Holidays", level=1)
    document.add_paragraph("Everyone gets 25 days.")
    table = document.add_table(rows=2, cols=2)
    for (row, column), value in {
        (0, 0): "Year",
        (0, 1): "Days",
        (1, 0): "2026",
        (1, 1): "25",
    }.items():
        table.cell(row, column).text = value
    merged = document.add_table(rows=1, cols=4)
    merged.cell(0, 0).merge(merged.cell(0, 1)).text = "Wide"
    merged.cell(0, 2).text = "Yes"
    merged.cell(0, 3).text = "Yes"
    document.add_paragraph("")  # empty paragraphs are skipped
    document.add_paragraph("The end.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_word_headings_paragraphs_and_tables_in_order() -> None:
    assert _kinds_and_texts(_word_file(), DOCX) == [
        ("heading", "Holidays"),
        ("paragraph", "Everyone gets 25 days."),
        ("table", "Year | Days\n2026 | 25"),
        # A merged cell spans two columns but is read once; equal neighbours are both kept.
        ("table", "Wide | Yes | Yes"),
        ("paragraph", "The end."),
    ]


def _resume_file() -> bytes:
    """Section titles typed by hand, as in many résumés: bold or capitals, no heading styles."""
    document = docx.Document()
    name = document.add_paragraph()
    name.add_run("Ada Lovelace").bold = True
    document.add_paragraph("Engineer who builds analytical engines and writes their programs.")
    title = document.add_paragraph()
    title.add_run("Achievements").bold = True
    document.add_paragraph("Published the first algorithm intended for a machine.")
    document.add_paragraph("PROJECTS")
    document.add_paragraph("Notes on the Analytical Engine, with a table of operations.")
    mixed = document.add_paragraph()
    mixed.add_run("Partly bold: ").bold = True
    mixed.add_run("the rest is not, so this is an ordinary paragraph")
    sentence = document.add_paragraph()
    sentence.add_run("A short bold sentence.").bold = True
    listed = document.add_paragraph(style="List Bullet")
    listed.add_run("Bold list item").bold = True
    document.add_paragraph("OK")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_word_headings_typed_by_hand_are_recognised() -> None:
    """KI-099: short all-bold or all-capital lines start sections; sentences, list items,
    partly bold lines and very short capitals do not."""
    assert _kinds_and_texts(_resume_file(), DOCX) == [
        ("heading", "Ada Lovelace"),
        ("paragraph", "Engineer who builds analytical engines and writes their programs."),
        ("heading", "Achievements"),
        ("paragraph", "Published the first algorithm intended for a machine."),
        ("heading", "PROJECTS"),
        ("paragraph", "Notes on the Analytical Engine, with a table of operations."),
        ("paragraph", "Partly bold: the rest is not, so this is an ordinary paragraph"),
        ("paragraph", "A short bold sentence."),
        ("paragraph", "Bold list item"),
        ("paragraph", "OK"),
    ]
    sections = [p.block.section for p in extract_document(_resume_file(), DOCX, MAX_PAGES).blocks]
    assert sections[3] == "Achievements" and sections[5] == "PROJECTS"


def test_word_metadata_and_no_page_headers() -> None:
    extracted = extract_document(_word_file(), DOCX, MAX_PAGES)

    assert extracted.metadata["title"] == "Handbook"
    assert extracted.metadata["author"] == "Grace"
    assert extracted.page_count is None
    assert all("confidential" not in p.block.text for p in extracted.blocks)


def test_word_file_that_is_not_a_zip_is_refused() -> None:
    with pytest.raises(CorruptFileError):
        extract_document(b"PK\x03\x04 broken archive", DOCX, MAX_PAGES)


def test_word_file_that_expands_too_much_is_refused() -> None:
    # A small file that unpacks to gigabytes (a "ZIP bomb") is stopped before unpacking.
    with pytest.raises(DocumentTooLargeError):
        parse_docx(_word_file(), max_expanded_bytes=1000)


def test_word_file_with_too_many_parts_is_refused() -> None:
    with pytest.raises(DocumentTooLargeError):
        parse_docx(_word_file(), max_entries=2)


# --- HTML --------------------------------------------------------------------------------

PAGE = """<!DOCTYPE html>
<html><head><title>Garden tips</title><meta name="author" content="Lin">
<style>p { color: red }</style><script>alert("hi")</script></head>
<body>
<nav>Home | About | Contact</nav>
<header>Site banner</header>
<h1>Watering</h1>
<p>Water <b>early</b> in the
   morning.<br>Not at noon.</p>
<!-- a comment -->
<ul><li>Roses</li><li>Tulips</li></ul>
<table><tr><th>Plant</th><th>Litres</th></tr><tr><td>Rose</td><td>2</td></tr></table>
<form><input name="q"><button>Search</button></form>
<footer>Copyright 2026</footer>
</body></html>"""


def test_html_keeps_the_visible_content_only() -> None:
    assert _kinds_and_texts(PAGE.encode(), HTML) == [
        ("heading", "Watering"),
        ("paragraph", "Water early in the morning. Not at noon."),
        ("paragraph", "Roses"),
        ("paragraph", "Tulips"),
        ("table", "Plant | Litres\nRose | 2"),
    ]


def test_html_metadata() -> None:
    metadata = extract_document(PAGE.encode(), HTML, MAX_PAGES).metadata

    assert metadata["title"] == "Garden tips"
    assert metadata["author"] == "Lin"


def test_html_title_outside_a_head_is_not_content() -> None:
    extracted = extract_document(b"<title>Tab</title><p>Body.</p>", HTML, MAX_PAGES)

    assert [p.block.text for p in extracted.blocks] == ["Body."]
    assert extracted.metadata["title"] == "Tab"


def test_html_without_a_title_uses_its_first_heading() -> None:
    metadata = extract_document(b"<h2>Notes</h2><p>Text.</p>", HTML, MAX_PAGES).metadata

    assert metadata["title"] == "Notes"


# --- Markdown and plain text -------------------------------------------------------------

MARKDOWN_TEXT = """# Guide

Read the [manual](https://example.com) and look at ![the diagram](d.png).

Setup
-----

| Step | Time |
|------|-----:|
| Install | 5 min |

```
pip  install  knowrix
```

---

Done.
"""


def test_markdown_headings_tables_code_and_links() -> None:
    assert _kinds_and_texts(MARKDOWN_TEXT.encode(), MARKDOWN) == [
        ("heading", "Guide"),
        ("paragraph", "Read the manual and look at the diagram."),
        ("heading", "Setup"),
        ("table", "Step | Time\nInstall | 5 min"),
        ("paragraph", "pip install knowrix"),
        ("paragraph", "Done."),
    ]


def test_markdown_sections_and_title() -> None:
    extracted = extract_document(MARKDOWN_TEXT.encode(), MARKDOWN, MAX_PAGES)

    assert extracted.metadata["title"] == "Guide"
    assert [p.block.section for p in extracted.blocks][-1] == "Setup"


def test_plain_text_paragraphs_are_split_at_blank_lines() -> None:
    text = "First line\nsecond line\n\n\n\nNext paragraph\r\n"

    assert _kinds_and_texts(text.encode(), TEXT) == [
        ("paragraph", "First line\nsecond line"),
        ("paragraph", "Next paragraph"),
    ]


def test_text_that_is_not_utf8_is_refused() -> None:
    with pytest.raises(CorruptFileError):
        extract_document("café".encode("utf-16"), TEXT, MAX_PAGES)


@pytest.mark.parametrize("content_type", [TEXT, MARKDOWN, HTML])
def test_document_without_text_is_refused(content_type: str) -> None:
    with pytest.raises(NoTextFoundError) as error:
        extract_document(
            b"  \n\n <p> </p>" if content_type == HTML else b"  \n\n ", content_type, 1
        )

    assert not isinstance(error.value, NeedsOcrError)


def test_unknown_file_type_is_refused() -> None:
    with pytest.raises(IngestionError):
        extract_document(b"data", "image/png", MAX_PAGES)


# --- What the pipeline adds --------------------------------------------------------------


def test_positions_point_into_the_whole_text() -> None:
    extracted = extract_document(MARKDOWN_TEXT.encode(), MARKDOWN, MAX_PAGES)
    whole = BLOCK_SEPARATOR.join(p.block.text for p in extracted.blocks)

    for positioned in extracted.blocks:
        assert whole[positioned.start_char : positioned.end_char] == positioned.block.text
    assert extracted.text_hash == hashlib.sha256(whole.encode()).hexdigest()
    assert extracted.metadata["char_count"] == len(whole)
    assert extracted.metadata["word_count"] == len(whole.split())
    assert extracted.metadata["block_count"] == len(extracted.blocks)


def test_same_text_in_a_different_file_has_the_same_hash() -> None:
    plain = extract_document(b"Hello world.\n\nSecond part.", TEXT, MAX_PAGES)
    markdown = extract_document(b"Hello   world.\n\n\n\nSecond part.\n", MARKDOWN, MAX_PAGES)

    assert plain.text_hash == markdown.text_hash


def test_every_block_kind_is_one_the_database_accepts() -> None:
    extracted = extract_document(_report_pdf(), PDF, MAX_PAGES)

    assert {p.block.kind for p in extracted.blocks} <= set(BlockKind)
