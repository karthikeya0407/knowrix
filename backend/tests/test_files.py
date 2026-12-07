"""Upload checks: safe file names, allowed types proven by content, size and hash."""

import hashlib
import io
import zipfile

import pytest

from app.core.exceptions import InvalidFileError, PayloadTooLargeError, UnsupportedFileTypeError
from app.core.files import DOCX, MARKDOWN, PDF, TEXT, check_file, clean_filename

LIMIT = 10_000
PDF_BYTES = b"%PDF-1.7\n% a tiny test file\n"


def _docx_bytes(*, with_document: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        if with_document:
            archive.writestr("word/document.xml", "<document/>")
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        ("report.pdf", "report.pdf"),
        ("../../etc/passwd.txt", "passwd.txt"),
        ("..\\..\\Windows\\win.ini.txt", "win.ini.txt"),
        ("C:\\Users\\someone\\notes.md", "notes.md"),
        ("bad\x00name\r\n.pdf", "badname.pdf"),
        ("..", "upload"),
        ("", "upload"),
        (None, "upload"),
    ],
)
def test_file_names_lose_folders_and_control_characters(sent: str | None, stored: str) -> None:
    assert clean_filename(sent) == stored


def test_very_long_file_names_are_shortened_but_keep_their_extension() -> None:
    name = clean_filename("a" * 400 + ".pdf")

    assert len(name) == 255
    assert name.endswith(".pdf")


@pytest.mark.parametrize(
    ("filename", "content", "content_type"),
    [
        ("paper.PDF", PDF_BYTES, PDF),
        ("letter.docx", _docx_bytes(), DOCX),
        ("notes.txt", "Grüße, 世界\n".encode(), TEXT),
        ("readme.md", b"# Title\n", MARKDOWN),
    ],
)
def test_allowed_files_are_accepted(filename: str, content: bytes, content_type: str) -> None:
    checked = check_file(filename, io.BytesIO(content), LIMIT)

    assert checked.content_type == content_type
    assert checked.size == len(content)
    assert checked.sha256 == hashlib.sha256(content).hexdigest()


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("program.exe", b"MZ\x90\x00"),
        ("no-extension", b"hello"),
        ("fake.pdf", b"MZ\x90\x00 an executable renamed to .pdf"),
        ("fake.docx", _docx_bytes(with_document=False)),
        ("fake.docx", b"not a zip file"),
        ("binary.txt", b"text\x00with a NUL byte"),
        ("latin1.txt", "café".encode("latin-1")),
    ],
)
def test_wrong_types_and_disguised_files_are_refused(filename: str, content: bytes) -> None:
    with pytest.raises(UnsupportedFileTypeError):
        check_file(filename, io.BytesIO(content), LIMIT)


def test_empty_file_is_refused() -> None:
    with pytest.raises(InvalidFileError):
        check_file("empty.txt", io.BytesIO(b""), LIMIT)


def test_file_over_the_limit_is_refused() -> None:
    with pytest.raises(PayloadTooLargeError):
        check_file("big.txt", io.BytesIO(b"x" * (LIMIT + 1)), LIMIT)


def test_file_is_rewound_after_checking() -> None:
    file = io.BytesIO(PDF_BYTES)

    check_file("paper.pdf", file, LIMIT)

    assert file.tell() == 0
