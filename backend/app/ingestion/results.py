"""What parsers return, and the errors they raise."""

from dataclasses import dataclass, field
from typing import Any

from app.models import BlockKind


@dataclass
class Block:
    """One heading, paragraph or table, with where it was found."""

    kind: BlockKind
    text: str
    page_number: int | None = None
    section: str | None = None


@dataclass
class ParsedDocument:
    """A parser's result: the blocks in reading order, plus what the file says about itself."""

    blocks: list[Block]
    # Title, author and creation date, if the file has them. Values are plain strings.
    metadata: dict[str, Any] = field(default_factory=dict)
    # Only formats with real pages (PDF) set these.
    page_count: int | None = None
    pages_without_text: list[int] = field(default_factory=list)


class IngestionError(Exception):
    """A file that cannot be ingested. The message is safe to show to the document's owner."""

    code = "ingestion_failed"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class CorruptFileError(IngestionError):
    code = "corrupt_file"


class EncryptedFileError(IngestionError):
    code = "encrypted_file"


class DocumentTooLargeError(IngestionError):
    code = "too_large"


class NoTextFoundError(IngestionError):
    code = "no_text"


class NeedsOcrError(NoTextFoundError):
    code = "needs_ocr"
