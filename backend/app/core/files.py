"""Checks for uploaded files: a safe name, an allowed type (proven by the content), size, hash.

The client's own Content-Type header is never trusted: the type comes from the file name's
extension, and the file's first bytes must match it.
"""

import codecs
import hashlib
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath
from typing import BinaryIO

from app.core.exceptions import InvalidFileError, PayloadTooLargeError, UnsupportedFileTypeError

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT = "text/plain"
MARKDOWN = "text/markdown"
HTML = "text/html"

# Accepted file extensions and the content type each one means. Anything else is refused.
ALLOWED_EXTENSIONS = {
    ".pdf": PDF,
    ".docx": DOCX,
    ".txt": TEXT,
    ".md": MARKDOWN,
    ".markdown": MARKDOWN,
    ".html": HTML,
    ".htm": HTML,
}

# The extension a stored file gets, chosen by the app (never taken from the client).
STORED_EXTENSIONS = {PDF: ".pdf", DOCX: ".docx", TEXT: ".txt", MARKDOWN: ".md", HTML: ".html"}

MAX_FILENAME_LENGTH = 255
_CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class CheckedFile:
    """An upload that passed every check."""

    filename: str
    content_type: str
    size: int
    sha256: str


def clean_filename(filename: str | None) -> str:
    """The name without any folder part or control characters, safe to store and display."""
    # PureWindowsPath understands both "\" and "/", so "../../x.pdf" and "C:\x.pdf" become "x.pdf".
    name = PureWindowsPath(filename or "").name
    name = unicodedata.normalize("NFC", name)
    name = "".join(char for char in name if unicodedata.category(char)[0] != "C").strip()
    if len(name) > MAX_FILENAME_LENGTH:
        suffix = PurePosixPath(name).suffix[:20]
        name = name[: MAX_FILENAME_LENGTH - len(suffix)] + suffix
    return name if name.strip(".") else "upload"


def check_file(filename: str | None, file: BinaryIO, max_bytes: int) -> CheckedFile:
    """Run every check on an uploaded file, or raise the error that explains the problem.

    Reads the whole file, so call it in a worker thread (it would block the server otherwise).
    """
    name = clean_filename(filename)
    content_type = ALLOWED_EXTENSIONS.get(PurePosixPath(name).suffix.lower())
    if content_type is None:
        raise UnsupportedFileTypeError(
            "Only PDF, DOCX, TXT, Markdown and HTML files can be uploaded."
        )

    size, sha256 = _measure(file)
    if size == 0:
        raise InvalidFileError("The file is empty.")
    if size > max_bytes:
        raise PayloadTooLargeError(f"The file is larger than the limit of {max_bytes} bytes.")
    if not _content_matches(content_type, file):
        raise UnsupportedFileTypeError("The file's content does not match its file type.")
    file.seek(0)
    return CheckedFile(filename=name, content_type=content_type, size=size, sha256=sha256)


def _measure(file: BinaryIO) -> tuple[int, str]:
    """Size in bytes and SHA-256 (as 64 hexadecimal characters) of the whole file."""
    file.seek(0)
    digest = hashlib.sha256()
    size = 0
    while chunk := file.read(_CHUNK_SIZE):
        digest.update(chunk)
        size += len(chunk)
    return size, digest.hexdigest()


def _content_matches(content_type: str, file: BinaryIO) -> bool:
    file.seek(0)
    if content_type == PDF:
        return file.read(5) == b"%PDF-"
    if content_type == DOCX:
        return _is_word_document(file)
    return _is_utf8_text(file)


def _is_word_document(file: BinaryIO) -> bool:
    """A DOCX file is a ZIP archive that contains word/document.xml. Nothing is extracted."""
    try:
        with zipfile.ZipFile(file) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


def _is_utf8_text(file: BinaryIO) -> bool:
    """Text files must be valid UTF-8 and contain no NUL bytes (which only binary files have)."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        while chunk := file.read(_CHUNK_SIZE):
            if b"\x00" in chunk:
                return False
            decoder.decode(chunk)
        decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return False
    return True
