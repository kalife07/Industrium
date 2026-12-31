"""Uploads, downloads and the rules for both. See docs/api.md, section 11.

A new file goes to quarantine/. Only a checked copy, written by the API, gets its own path, so an
upload link that is used again can't replace a file that was already checked.
"""

import hashlib
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID, uuid4

import sqlalchemy as sa
from anyio import CapacityLimiter, to_thread
from fastapi import BackgroundTasks, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import ApiError, not_found
from app.core.pagination import fetch_page
from app.core.storage import MAX_BYTES, MIME_TYPES, UPLOAD_LINK, Storage
from app.models import Document, Expense, Lease, Payment, Property, Tenant, Ticket
from app.models.enums import DocumentStatus, DocumentType
from app.modules.documents import files
from app.modules.documents.schemas import (
    DocumentFilters,
    DocumentList,
    DocumentOut,
    DownloadLink,
    UploadLink,
    UploadRequest,
)

PHOTOS = {DocumentType.PROPERTY_PHOTO, DocumentType.TICKET_PHOTO}
SHOWN = PHOTOS | {DocumentType.PROPERTY_MAP}  # on the page itself, not opened one by one
IDENTITY = {DocumentType.ID_CARD, DocumentType.PASSPORT}
GENERATED = {DocumentType.RECEIPT, DocumentType.LEASE_CONTRACT}
MAX_TICKET_PHOTOS = 10
DOWNLOAD_LINK = timedelta(minutes=5)
PHOTO_LINK = timedelta(hours=1)  # a page with photos stays open longer
EXTENSION = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAP_TYPES = {files.MIME_TYPE[format] for format in files.MAP_FORMATS}
# The same rule as the database: which record each type belongs to.
PARENT_OF = {
    DocumentType.TITLE_DEED: "property_id",
    DocumentType.PROPERTY_PHOTO: "property_id",
    DocumentType.PROPERTY_MAP: "property_id",
    DocumentType.ID_CARD: "tenant_id",
    DocumentType.PASSPORT: "tenant_id",
    DocumentType.SIGNED_LEASE: "lease_id",
    DocumentType.INVOICE: "expense_id",
    DocumentType.TICKET_PHOTO: "ticket_id",
}
CAN_BE_UNLINKED = {DocumentType.INVOICE, DocumentType.SIGNED_LEASE}  # AI reads them first
PARENT_MODEL = {
    "property_id": Property,
    "tenant_id": Tenant,
    "lease_id": Lease,
    "payment_id": Payment,
    "expense_id": Expense,
    "ticket_id": Ticket,
}
# A large photo takes much memory while it is open, so only two at a time.
file_checks = CapacityLimiter(2)


def _refused(code: str, message: str, reason: str | None = None) -> ApiError:
    details = {"reason": reason} if reason else None
    return ApiError(HTTPStatus.UNPROCESSABLE_ENTITY, code, message, details)


def _conflict(code: str, message: str) -> ApiError:
    return ApiError(HTTPStatus.CONFLICT, code, message)


async def start_upload(
    session: AsyncSession, storage: Storage, landlord: LandlordAccount, data: UploadRequest
) -> UploadLink:
    if data.type in GENERATED:
        raise _refused("DOCUMENT_TYPE_NOT_UPLOADABLE", "The app makes these documents itself.")
    if data.type is DocumentType.PROPERTY_MAP:
        if data.mime_type not in MAP_TYPES:
            raise _refused("FILE_TYPE_NOT_ALLOWED", "Send the map as a JPEG or PNG.")
    elif data.mime_type not in MIME_TYPES or (
        data.type in PHOTOS and data.mime_type == "application/pdf"
    ):
        raise _refused("FILE_TYPE_NOT_ALLOWED", "Send a JPEG, PNG or WebP, or a PDF document.")
    if data.size_bytes > MAX_BYTES:
        raise _refused("FILE_TOO_LARGE", "Files can have up to 20 MB.")
    await _check_parent(session, landlord.organization.id, data)

    document_id = uuid4()
    path = f"quarantine/{landlord.organization.id}/{document_id}"
    url, expires_at = await storage.upload_link(path)
    session.add(
        Document(
            id=document_id,
            organization_id=landlord.organization.id,
            type=data.type,
            storage_path=path,
            file_name=_clean_name(data.file_name),
            uploaded_by_user_id=landlord.user.id,
            **data.parents(),
        )
    )
    return UploadLink(document_id=document_id, upload_url=url, expires_at=expires_at)


async def _check_parent(session: AsyncSession, organization_id: UUID, data: UploadRequest) -> None:
    parents = data.parents()
    if not parents and data.type in CAN_BE_UNLINKED:
        return
    needed = PARENT_OF.get(data.type)
    if len(parents) != 1 or (needed and needed not in parents):
        raise _refused("DOCUMENT_PARENT_INVALID", "This type belongs to another kind of record.")
    [(name, parent_id)] = parents.items()
    model = PARENT_MODEL[name]
    found = select(model.id).where(model.organization_id == organization_id, model.id == parent_id)
    if data.type is DocumentType.TICKET_PHOTO:
        found = found.with_for_update()  # so two uploads at once can't both be the tenth photo
    if await session.scalar(found) is None:
        raise not_found()
    if data.type is DocumentType.TICKET_PHOTO:
        still_open = Document.created_at > func.now() - UPLOAD_LINK
        photos = await session.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                Document.organization_id == organization_id,
                Document.ticket_id == parent_id,
                Document.type == DocumentType.TICKET_PHOTO,
                (Document.status == DocumentStatus.AVAILABLE)
                | ((Document.status == DocumentStatus.PENDING) & still_open),
            )
        )
        if (photos or 0) >= MAX_TICKET_PHOTOS:
            raise _refused("TOO_MANY_PHOTOS", "A ticket can have up to 10 photos.")


def _clean_name(name: str) -> str:
    """Without folders or invisible characters. Only shown, never used as a path."""
    last = name.replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(letter for letter in last if letter.isprintable()).strip() or "file"


async def complete(
    session: AsyncSession,
    storage: Storage,
    afterwards: BackgroundTasks,
    landlord: LandlordAccount,
    document_id: UUID,
) -> DocumentOut:
    document = await _get(session, landlord.organization.id, document_id, lock=True)
    if document.status is not DocumentStatus.PENDING:
        raise _conflict("DOCUMENT_NOT_PENDING", "This upload is already finished.")
    quarantined = document.storage_path
    content = await storage.read(quarantined)
    if content is None:
        raise _refused("FILE_MISSING", "The file hasn't been uploaded.")

    is_photo, is_map = document.type in PHOTOS, document.type is DocumentType.PROPERTY_MAP
    try:
        checked = await to_thread.run_sync(
            lambda: files.check(content, is_photo=is_photo, is_map=is_map), limiter=file_checks
        )
    except files.FileRejectedError as error:
        document.status = DocumentStatus.REJECTED
        await session.commit()  # the error below would undo it
        await storage.remove([quarantined])
        raise _refused("FILE_REJECTED", "This file can't be used.", error.reason) from None

    path = f"{landlord.organization.id}/{document.id}.{EXTENSION[checked.mime_type]}"
    await storage.save(path, checked.content, checked.mime_type)
    document.status = DocumentStatus.AVAILABLE
    document.storage_path = path
    document.mime_type = checked.mime_type
    document.size_bytes = len(checked.content)
    document.sha256 = hashlib.sha256(checked.content).hexdigest()
    await session.flush()
    afterwards.add_task(storage.remove, [quarantined])
    [output] = await _outputs(storage, [document])
    return output


async def save_generated(
    session: AsyncSession,
    storage: Storage,
    landlord: LandlordAccount,
    type: DocumentType,
    file_name: str,
    pdf: bytes,
    **parent: UUID,
) -> DocumentOut:
    """A PDF the app made itself, for the record in `parent`. It needs no quarantine."""
    document_id = uuid4()
    path = f"{landlord.organization.id}/{document_id}.pdf"
    await storage.save(path, pdf, "application/pdf")
    document = Document(
        id=document_id,
        organization_id=landlord.organization.id,
        type=type,
        status=DocumentStatus.AVAILABLE,
        storage_path=path,
        file_name=file_name,
        mime_type="application/pdf",
        size_bytes=len(pdf),
        sha256=hashlib.sha256(pdf).hexdigest(),
        uploaded_by_user_id=landlord.user.id,
        **parent,
    )
    session.add(document)
    await session.flush()
    [output] = await _outputs(storage, [document])
    return output


async def find(
    session: AsyncSession, storage: Storage, organization_id: UUID, filters: DocumentFilters
) -> DocumentList:
    """Only checked files. An unfinished or rejected upload is of no use to anyone."""
    query = select(Document).where(
        Document.organization_id == organization_id, Document.status == DocumentStatus.AVAILABLE
    )
    if filters.unlinked:
        query = query.where(*(getattr(Document, name).is_(None) for name in PARENT_MODEL))
    for name, parent_id in filters.parents().items():
        query = query.where(getattr(Document, name) == parent_id)
    if filters.type:
        query = query.where(Document.type == filters.type)
    rows, meta = await fetch_page(
        session, query.order_by(Document.created_at, Document.id), filters
    )
    return DocumentList(data=await _outputs(storage, [row[0] for row in rows]), meta=meta)


async def download_link(
    session: AsyncSession,
    storage: Storage,
    request: Request,
    landlord: LandlordAccount,
    document_id: UUID,
) -> DownloadLink:
    document = await _get(session, landlord.organization.id, document_id)
    if document.status is not DocumentStatus.AVAILABLE:
        raise _conflict("DOCUMENT_NOT_AVAILABLE", "This file isn't ready.")
    expires_at = datetime.now(UTC) + DOWNLOAD_LINK
    links = await storage.links([document.storage_path], DOWNLOAD_LINK)
    if document.storage_path not in links:
        raise _conflict("DOCUMENT_NOT_AVAILABLE", "This file is no longer in storage.")
    if document.type in IDENTITY:
        await _record(session, request, landlord, "ID_DOCUMENT_VIEWED", document)
    return DownloadLink(url=links[document.storage_path], expires_at=expires_at)


async def delete(
    session: AsyncSession,
    storage: Storage,
    request: Request,
    afterwards: BackgroundTasks,
    landlord: LandlordAccount,
    document_id: UUID,
) -> None:
    document = await _get(session, landlord.organization.id, document_id, lock=True)
    if document.type in GENERATED:
        raise _conflict("DOCUMENT_NOT_DELETABLE", "Receipts and contracts are kept.")
    await session.delete(document)
    await session.flush()
    await _record(session, request, landlord, "DOCUMENT_DELETED", document)
    afterwards.add_task(storage.remove, [document.storage_path])


async def drop_unfinished(session: AsyncSession, property_id: UUID) -> list[str]:
    """Uploads that were never finished or were rejected. Nobody sees them, so they must not keep
    a property from being deleted. Returns the paths of their files."""
    paths = await session.scalars(
        sa.delete(Document)
        .where(Document.property_id == property_id, Document.status != DocumentStatus.AVAILABLE)
        .returning(Document.storage_path)
    )
    return list(paths)


async def drop_of_tenant(session: AsyncSession, tenant_id: UUID) -> list[str]:
    """All files of a tenant who is being deleted. Returns their paths."""
    paths = await session.scalars(
        sa.delete(Document).where(Document.tenant_id == tenant_id).returning(Document.storage_path)
    )
    return list(paths)


async def _get(
    session: AsyncSession, organization_id: UUID, document_id: UUID, *, lock: bool = False
) -> Document:
    query = select(Document).where(
        Document.organization_id == organization_id, Document.id == document_id
    )
    document: Document | None = await session.scalar(query.with_for_update() if lock else query)
    if document is None:
        raise not_found()
    return document


async def _outputs(storage: Storage, documents: list[Document]) -> list[DocumentOut]:
    pictures = [document.storage_path for document in documents if document.type in SHOWN]
    links = await storage.links(pictures, PHOTO_LINK)
    return [
        DocumentOut.model_validate(document).model_copy(
            update={"url": links.get(document.storage_path)}
        )
        for document in documents
    ]


async def _record(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    action: str,
    document: Document,
) -> None:
    await audit.record(
        session,
        request,
        organization_id=landlord.organization.id,
        actor_user_id=landlord.user.id,
        action=action,
        entity_type="document",
        entity_id=document.id,
        changes={"type": document.type.value},
    )
