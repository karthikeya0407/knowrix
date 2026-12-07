"""Uploading, listing, reading and deleting documents, limited to what the caller may see."""

import logging
import uuid
from pathlib import PurePosixPath
from typing import BinaryIO

from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ConflictError, InvalidFileError, NotFoundError
from app.core.files import STORED_EXTENSIONS, CheckedFile, check_file
from app.core.storage import FileStorage
from app.models import Document, DocumentStatus, DocumentVersion, User
from app.repositories.audit import AuditEventRepository
from app.repositories.documents import DocumentRepository, DocumentVersionRepository

logger = logging.getLogger(__name__)

# Administrators may see and delete every document; everyone else only their own.
ADMIN_ROLE = "administrator"

NOT_FOUND = "Document not found."


class DocumentService:
    def __init__(
        self, session: AsyncSession, settings: Settings, storage: FileStorage, user: User
    ) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage
        self.user = user
        # None means "any owner". Someone else's document is reported as not found (404),
        # so nobody can find out that it exists.
        self.owner_filter = None if user.role.name == ADMIN_ROLE else user.id
        self.documents = DocumentRepository(session)
        self.versions = DocumentVersionRepository(session)
        self.audit = AuditEventRepository(session)

    async def upload(self, upload: UploadFile, title: str | None) -> Document:
        """Create a new document whose first version is the uploaded file."""
        checked = await self._check(upload)
        document = await self.documents.add(
            Document(
                owner_id=self.user.id,
                title=title or PurePosixPath(checked.filename).stem or checked.filename,
                original_filename=checked.filename,
                content_type=checked.content_type,
            )
        )
        await self._store_and_commit(document, checked, upload.file, 1, "document.uploaded")
        return await self.get(document.id)

    async def add_version(self, document_id: uuid.UUID, upload: UploadFile) -> Document:
        """Add a newer file to an existing document. It must be the same type of file."""
        document = await self._get(document_id, for_update=True)
        checked = await self._check(upload)
        if checked.content_type != document.content_type:
            raise InvalidFileError("A new version must be the same type of file as the document.")
        if await self.versions.get_by_hash(document.id, checked.sha256) is not None:
            raise ConflictError("This file is already stored for this document.")

        version_number = await self.versions.latest_number(document.id) + 1
        document.original_filename = checked.filename
        # New content has not been processed yet.
        document.status = DocumentStatus.UPLOADED
        await self._store_and_commit(
            document, checked, upload.file, version_number, "document.version_added"
        )
        return await self.get(document.id)

    async def get(self, document_id: uuid.UUID) -> Document:
        """One document with all its versions."""
        return await self._get(document_id, with_versions=True)

    async def list_documents(self, limit: int, offset: int) -> tuple[list[Document], int]:
        """One page of documents (newest first) and the total number of documents."""
        items = await self.documents.list_visible(self.owner_filter, limit, offset)
        total = await self.documents.count_visible(self.owner_filter)
        return items, total

    async def delete(self, document_id: uuid.UUID) -> None:
        """Delete a document, its versions and their files."""
        document = await self._get(document_id, for_update=True)
        keys = await self.versions.storage_paths(document.id)
        await self.documents.delete(document)
        await self.audit.record(
            "document.deleted",
            actor_id=self.user.id,
            target_type="document",
            target_id=document.id,
            details={"versions": len(keys)},
        )
        await self.session.commit()

        # Files are removed after the commit: if this fails, an unused file is left behind,
        # never a document whose file is missing.
        for key in keys:
            try:
                await self.storage.delete(key)
            except OSError:
                logger.warning("could not delete a stored file", extra={"key": key})

    async def _get(
        self, document_id: uuid.UUID, *, with_versions: bool = False, for_update: bool = False
    ) -> Document:
        document = await self.documents.get_visible(
            document_id, self.owner_filter, with_versions=with_versions, for_update=for_update
        )
        if document is None:
            raise NotFoundError(NOT_FOUND)
        return document

    async def _check(self, upload: UploadFile) -> CheckedFile:
        # Reading and hashing the whole file runs in a worker thread, not on the event loop.
        return await run_in_threadpool(
            check_file, upload.filename, upload.file, self.settings.max_upload_bytes
        )

    async def _store_and_commit(
        self,
        document: Document,
        checked: CheckedFile,
        file: BinaryIO,
        version_number: int,
        action: str,
    ) -> None:
        """Save the file, record the version and the audit event, then commit.

        If anything fails after the file was saved, the file is removed again, so the folder
        never fills up with files that no document points to.
        """
        key = f"{document.id}/{uuid.uuid4().hex}{STORED_EXTENSIONS[checked.content_type]}"
        await self.storage.save(key, file)
        try:
            await self.versions.add(
                DocumentVersion(
                    document_id=document.id,
                    version_number=version_number,
                    content_hash=checked.sha256,
                    file_size_bytes=checked.size,
                    storage_path=key,
                )
            )
            await self.audit.record(
                action,
                actor_id=self.user.id,
                target_type="document",
                target_id=document.id,
                details={"version": version_number},
            )
            await self.session.commit()
        except BaseException:
            await self.storage.delete(key)
            raise
