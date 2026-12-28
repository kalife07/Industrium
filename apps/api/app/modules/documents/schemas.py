from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import Field, model_validator

from app.core.pagination import Page, PageRequest
from app.core.schemas import Input, Name, Output
from app.models.enums import DocumentStatus, DocumentType
from app.models.support import PARENTS


class ParentIds(Input):
    """The record a document belongs to."""

    property_id: UUID | None = None
    tenant_id: UUID | None = None
    lease_id: UUID | None = None
    payment_id: UUID | None = None
    expense_id: UUID | None = None
    ticket_id: UUID | None = None

    def parents(self) -> dict[str, UUID]:
        return {name: value for name in PARENTS if (value := getattr(self, name)) is not None}


class UploadRequest(ParentIds):
    type: DocumentType
    file_name: Name
    mime_type: str = Field(max_length=100)
    size_bytes: int = Field(gt=0)


class DocumentFilters(ParentIds, PageRequest):
    unlinked: bool = False
    type: DocumentType | None = None

    @model_validator(mode="after")
    def one_parent(self) -> Self:
        if len(self.parents()) + self.unlinked != 1:
            raise ValueError("Give one parent ID, or unlinked=true")
        return self


class UploadLink(Output):
    document_id: UUID
    upload_url: str
    expires_at: datetime


class DownloadLink(Output):
    url: str
    expires_at: datetime


class DocumentOut(Output):
    id: UUID
    type: DocumentType
    status: DocumentStatus
    file_name: str
    mime_type: str | None
    size_bytes: int | None
    property_id: UUID | None
    tenant_id: UUID | None
    lease_id: UUID | None
    payment_id: UUID | None
    expense_id: UUID | None
    ticket_id: UUID | None
    url: str | None = None
    created_at: datetime


class DocumentList(Page[DocumentOut]):
    pass
