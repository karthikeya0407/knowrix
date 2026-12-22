"""Where uploaded files are kept. Only this module reads or writes the upload folder.

Files are stored under keys chosen by the app, such as "<document id>/<random id>.pdf",
never under the name the client sent.
"""

import contextlib
import os
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Annotated, BinaryIO, Protocol

from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool

_COPY_BUFFER_SIZE = 1024 * 1024


class FileStorage(Protocol):
    """What the app needs from a file store. A cloud store can implement the same methods."""

    async def save(self, key: str, file: BinaryIO) -> None: ...

    async def load(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...


class LocalFileStorage:
    """Files on the local disk, inside one folder."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    async def save(self, key: str, file: BinaryIO) -> None:
        # Disk work runs in a worker thread, so the server keeps answering other requests.
        await run_in_threadpool(self._save, self._path(key), file)

    async def load(self, key: str) -> bytes:
        """The whole file. Raises FileNotFoundError if it is gone."""
        return await run_in_threadpool(self._path(key).read_bytes)

    async def delete(self, key: str) -> None:
        """Delete a file. A file that is already gone is not an error."""
        await run_in_threadpool(self._delete, self._path(key))

    async def stored_keys(self, min_age_seconds: float) -> list[str]:
        """Keys of the files this app stored ("<uuid>/<32 hex>.<ext>") that were last written
        more than `min_age_seconds` ago. Anything else in the folder is never listed."""
        return await run_in_threadpool(self._stored_keys, min_age_seconds)

    def _stored_keys(self, min_age_seconds: float) -> list[str]:
        if not self.root.is_dir():
            return []
        limit = time.time() - min_age_seconds
        keys = []
        for folder in self.root.iterdir():
            if not folder.is_dir() or not _is_uuid(folder.name):
                continue
            for path in folder.iterdir():
                if (
                    path.is_file()
                    and _STORED_NAME.fullmatch(path.name)
                    and path.stat().st_mtime < limit
                ):
                    keys.append(f"{folder.name}/{path.name}")
        return sorted(keys)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        # Keys are made by the app, but never allow one that points outside the folder.
        if path == self.root or not path.is_relative_to(self.root):
            raise ValueError("storage key points outside the upload folder")
        return path

    @staticmethod
    def _save(path: Path, file: BinaryIO) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary name first, so a half-written file never has the real name.
        partial = path.with_name(f".{path.name}.{uuid.uuid4().hex}.part")
        file.seek(0)
        try:
            with partial.open("xb") as target:
                shutil.copyfileobj(file, target, _COPY_BUFFER_SIZE)
            os.replace(partial, path)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise

    def _delete(self, path: Path) -> None:
        path.unlink(missing_ok=True)
        if path.parent != self.root:
            # Remove the document's folder once its last file is gone.
            with contextlib.suppress(OSError):
                path.parent.rmdir()


# The names `_store_and_commit` gives files: a random hex id and a known extension.
_STORED_NAME = re.compile(r"[0-9a-f]{32}\.(pdf|docx|txt|md|html)")


def _is_uuid(name: str) -> bool:
    try:
        return str(uuid.UUID(name)) == name
    except ValueError:
        return False


def get_storage(request: Request) -> FileStorage:
    """The app's file storage, attached in create_app."""
    return request.app.state.storage


# Use this in an endpoint's parameters: `storage: StorageDep`.
StorageDep = Annotated[FileStorage, Depends(get_storage)]
