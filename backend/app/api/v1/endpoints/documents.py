"""Document endpoints: upload, versions, list, read, status, processing, content, chunks,
embeddings and delete. All need a login."""

import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)

from app.api.dependencies import CurrentUser, EmbedderDep, SettingsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.schemas.documents import (
    ChunkMetricsResponse,
    ChunkPreviewRequest,
    ChunkPreviewResponse,
    ChunkResponse,
    DocumentBlockResponse,
    DocumentChunksResponse,
    DocumentContentResponse,
    DocumentDetailResponse,
    DocumentEmbeddingsResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
    EmbeddingModelResponse,
)
from app.services.documents import DocumentService
from app.services.ingestion import IngestionRunner

router = APIRouter(prefix="/documents", tags=["documents"])


def get_document_service(
    session: SessionDep,
    settings: SettingsDep,
    storage: StorageDep,
    user: CurrentUser,
    embedder: EmbedderDep,
) -> DocumentService:
    return DocumentService(session, settings, storage, user, embedder)


def get_ingestion_runner(
    request: Request, settings: SettingsDep, storage: StorageDep, embedder: EmbedderDep
) -> IngestionRunner:
    # Runs after the response is sent, so it opens its own database sessions.
    return IngestionRunner(request.app.state.database.session_factory, storage, settings, embedder)


# Every endpoint below gets a service for the logged-in user (and so requires a login).
ServiceDep = Annotated[DocumentService, Depends(get_document_service)]
RunnerDep = Annotated[IngestionRunner, Depends(get_ingestion_runner)]
UploadedFile = Annotated[
    UploadFile, File(description="PDF, DOCX, TXT, Markdown or HTML; 25 MB at most by default.")
]


@router.post("/upload", status_code=status.HTTP_201_CREATED, response_model=DocumentDetailResponse)
async def upload_document(
    service: ServiceDep,
    runner: RunnerDep,
    background_tasks: BackgroundTasks,
    file: UploadedFile,
    title: Annotated[str | None, Form(min_length=1, max_length=255)] = None,
) -> DocumentDetailResponse:
    """Upload a file as a new document (version 1). The title defaults to the file name.

    Its text is read in the background; follow the progress at /documents/{id}/status.
    """
    document, job_id = await service.upload(file, title)
    background_tasks.add_task(runner.run, job_id)
    return DocumentDetailResponse.model_validate(document)


@router.post(
    "/{document_id}/versions",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentDetailResponse,
)
async def add_document_version(
    document_id: uuid.UUID,
    service: ServiceDep,
    runner: RunnerDep,
    background_tasks: BackgroundTasks,
    file: UploadedFile,
) -> DocumentDetailResponse:
    """Upload a newer file for a document. It must be the same type of file."""
    document, job_id = await service.add_version(document_id, file)
    background_tasks.add_task(runner.run, job_id)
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
    """The document's processing status, and the reason if processing failed."""
    return DocumentStatusResponse.model_validate(await service.get_status(document_id))


@router.post(
    "/{document_id}/process",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentStatusResponse,
)
async def process_document(
    document_id: uuid.UUID,
    service: ServiceDep,
    runner: RunnerDep,
    background_tasks: BackgroundTasks,
) -> DocumentStatusResponse:
    """Read the newest version's text again, e.g. after processing failed."""
    processing_status, job_id = await service.process_again(document_id)
    background_tasks.add_task(runner.run, job_id)
    return DocumentStatusResponse.model_validate(processing_status)


@router.get("/{document_id}/content", response_model=DocumentContentResponse)
async def get_document_content(
    document_id: uuid.UUID,
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentContentResponse:
    """The newest version's text as blocks (headings, paragraphs, tables), one page at a time."""
    content = await service.get_content(document_id, limit, offset)
    return DocumentContentResponse(
        document_id=content.document_id,
        version_number=content.version_number,
        page_count=content.page_count,
        metadata=content.metadata,
        blocks=[DocumentBlockResponse.model_validate(block) for block in content.blocks],
        total=content.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}/chunks", response_model=DocumentChunksResponse)
async def get_document_chunks(
    document_id: uuid.UUID,
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentChunksResponse:
    """The newest version's chunks (the pieces search will use), one page at a time."""
    result = await service.get_chunks(document_id, limit, offset)
    return DocumentChunksResponse(
        document_id=result.document_id,
        version_number=result.version_number,
        chunking=result.chunking,
        chunks=[ChunkResponse.model_validate(chunk) for chunk in result.chunks],
        total=result.total,
        limit=limit,
        offset=offset,
    )


@router.post("/{document_id}/chunks/preview", response_model=ChunkPreviewResponse)
async def preview_document_chunks(
    document_id: uuid.UUID,
    chunking: ChunkPreviewRequest,
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChunkPreviewResponse:
    """Try other chunking settings on the newest version and see the chunks and their numbers.

    Nothing is saved: the stored chunks stay as they are.
    """
    preview = await service.preview_chunks(document_id, chunking.to_config(), limit, offset)
    return ChunkPreviewResponse(
        document_id=preview.document_id,
        version_number=preview.version_number,
        chunking=preview.chunking,
        metrics=ChunkMetricsResponse.model_validate(preview.metrics),
        chunks=[ChunkResponse.model_validate(chunk) for chunk in preview.chunks],
        total=preview.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}/embeddings", response_model=DocumentEmbeddingsResponse)
async def get_document_embeddings(
    document_id: uuid.UUID, service: ServiceDep
) -> DocumentEmbeddingsResponse:
    """Which embedding model the newest version's chunks were embedded with, and how many.

    `complete` is false after the embedding model was changed, until the document is
    processed again or the backfill has run. The document must be ready.
    """
    result = await service.get_embeddings(document_id)
    return DocumentEmbeddingsResponse(
        document_id=result.document_id,
        version_number=result.version_number,
        current_model=result.current_model,
        chunk_count=result.chunk_count,
        embedded_count=result.embedded_count,
        complete=result.embedded_count == result.chunk_count,
        embedding=result.embedding,
        models=[EmbeddingModelResponse.model_validate(model) for model in result.models],
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, service: ServiceDep) -> None:
    """Delete a document with all its versions and files."""
    await service.delete(document_id)
