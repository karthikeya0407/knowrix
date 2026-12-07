"""Document endpoints: upload, versions, list, read, status and delete. All need a login."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.api.dependencies import CurrentUser, SettingsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.schemas.documents import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
)
from app.services.documents import DocumentService

router = APIRouter(prefix="/documents", tags=["documents"])


def get_document_service(
    session: SessionDep, settings: SettingsDep, storage: StorageDep, user: CurrentUser
) -> DocumentService:
    return DocumentService(session, settings, storage, user)


# Every endpoint below gets a service for the logged-in user (and so requires a login).
ServiceDep = Annotated[DocumentService, Depends(get_document_service)]
UploadedFile = Annotated[
    UploadFile, File(description="PDF, DOCX, TXT, Markdown or HTML; 25 MB at most by default.")
]


@router.post("/upload", status_code=status.HTTP_201_CREATED, response_model=DocumentDetailResponse)
async def upload_document(
    service: ServiceDep,
    file: UploadedFile,
    title: Annotated[str | None, Form(min_length=1, max_length=255)] = None,
) -> DocumentDetailResponse:
    """Upload a file as a new document (version 1). The title defaults to the file name."""
    document = await service.upload(file, title)
    return DocumentDetailResponse.model_validate(document)


@router.post(
    "/{document_id}/versions",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentDetailResponse,
)
async def add_document_version(
    document_id: uuid.UUID, service: ServiceDep, file: UploadedFile
) -> DocumentDetailResponse:
    """Upload a newer file for a document. It must be the same type of file."""
    document = await service.add_version(document_id, file)
    return DocumentDetailResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentListResponse:
    """Your documents, newest first, one page at a time."""
    items, total = await service.list_documents(limit, offset)
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(document_id: uuid.UUID, service: ServiceDep) -> DocumentDetailResponse:
    """One document with all its versions."""
    return DocumentDetailResponse.model_validate(await service.get(document_id))


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: uuid.UUID, service: ServiceDep
) -> DocumentStatusResponse:
    """The document's processing status (processing starts in Phase 5)."""
    return DocumentStatusResponse.model_validate(await service.get(document_id))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, service: ServiceDep) -> None:
    """Delete a document with all its versions and files."""
    await service.delete(document_id)
