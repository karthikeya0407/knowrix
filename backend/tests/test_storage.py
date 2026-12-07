"""Local file storage: files stay inside the upload folder and are saved whole or not at all."""

import io
from pathlib import Path

import pytest

from app.core.storage import LocalFileStorage


class BrokenFile(io.BytesIO):
    """A file that fails halfway through reading, like a dropped connection."""

    def read(self, size: int | None = -1) -> bytes:
        raise OSError("connection lost")


@pytest.mark.anyio
async def test_saved_file_can_be_found_under_its_key(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    await storage.save("doc-1/file-1.pdf", io.BytesIO(b"%PDF-1.7"))

    assert (tmp_path / "doc-1" / "file-1.pdf").read_bytes() == b"%PDF-1.7"


@pytest.mark.anyio
async def test_delete_removes_the_file_and_its_empty_folder(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    await storage.save("doc-1/file-1.pdf", io.BytesIO(b"%PDF-1.7"))

    await storage.delete("doc-1/file-1.pdf")
    await storage.delete("doc-1/file-1.pdf")  # already gone: not an error

    assert not (tmp_path / "doc-1").exists()
    assert tmp_path.exists()


@pytest.mark.anyio
@pytest.mark.parametrize("key", ["../outside.pdf", "doc/../../outside.pdf", ""])
async def test_keys_cannot_leave_the_upload_folder(tmp_path: Path, key: str) -> None:
    storage = LocalFileStorage(tmp_path / "uploads")

    with pytest.raises(ValueError, match="outside the upload folder"):
        await storage.save(key, io.BytesIO(b"x"))
    assert not (tmp_path / "outside.pdf").exists()


@pytest.mark.anyio
async def test_failed_save_leaves_no_file_behind(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)

    with pytest.raises(OSError, match="connection lost"):
        await storage.save("doc-1/file-1.pdf", BrokenFile(b"data"))

    assert list((tmp_path / "doc-1").iterdir()) == []
