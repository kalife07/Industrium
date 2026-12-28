from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request

from app.core.auth import Landlord
from app.core.database import Session
from app.core.storage import FileStorage
from app.modules.documents import service
from app.modules.documents.schemas import (
    DocumentFilters,
    DocumentList,
    DocumentOut,
    DownloadLink,
    UploadLink,
    UploadRequest,
)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload-url", status_code=HTTPStatus.CREATED)
async def create_upload_link(
    data: UploadRequest, landlord: Landlord, session: Session, storage: FileStorage
) -> UploadLink:
    """The browser then sends the file straight to storage, and calls `complete`."""
    return await service.start_upload(session, storage, landlord, data)


@router.post("/{document_id}/complete")
async def complete_upload(
    document_id: UUID,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    afterwards: BackgroundTasks,
) -> DocumentOut:
    """Checks the uploaded file, removes location data, and releases it."""
    return await service.complete(session, storage, afterwards, landlord, document_id)


@router.get("")
async def list_documents(
    filters: Annotated[DocumentFilters, Query()],
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
) -> DocumentList:
    return await service.find(session, storage, landlord.organization.id, filters)


@router.get("/{document_id}/download-url")
async def create_download_link(
    document_id: UUID,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    request: Request,
) -> DownloadLink:
    return await service.download_link(session, storage, request, landlord, document_id)


@router.delete("/{document_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_document(
    document_id: UUID,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    request: Request,
    afterwards: BackgroundTasks,
) -> None:
    await service.delete(session, storage, request, afterwards, landlord, document_id)
