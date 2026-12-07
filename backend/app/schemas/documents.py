"""Response shapes for the document endpoints. Storage locations are never shown."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.models import DocumentStatus


class DocumentVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    # SHA-256 of the file: lets a client check that its upload arrived unchanged.
    content_hash: str
    file_size_bytes: int
    created_at: datetime


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    original_filename: str
    content_type: str
    status: DocumentStatus
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentResponse):
    versions: list[DocumentVersionResponse]

    @field_validator("versions")
    @classmethod
    def _oldest_first(
        cls, versions: list[DocumentVersionResponse]
    ) -> list[DocumentVersionResponse]:
        return sorted(versions, key=lambda version: version.version_number)


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    # How many documents there are in total, so a client can show page numbers.
    total: int
    limit: int
    offset: int


class DocumentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: DocumentStatus
    updated_at: datetime
