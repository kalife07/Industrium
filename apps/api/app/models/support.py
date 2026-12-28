from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import OrganizationRecord, enum, same_organization, unique
from app.models.enums import (
    CommentAuthorRole,
    DocumentStatus,
    DocumentType,
    ReadingKind,
    ReadingStatus,
    TicketCategory,
    TicketStatus,
)


class Ticket(OrganizationRecord):
    __tablename__ = "tickets"
    __table_args__ = (
        unique("organization_id", "id"),
        same_organization("properties", "property_id"),
        same_organization(
            "leases", "lease_id", "property_id", "tenant_id", to=("id", "property_id", "tenant_id")
        ),
        Index("tickets_status_idx", "organization_id", "status"),
        Index("tickets_property_idx", "property_id"),
        Index("tickets_tenant_idx", "tenant_id"),
    )

    property_id: Mapped[UUID]
    lease_id: Mapped[UUID | None]
    tenant_id: Mapped[UUID | None]
    opened_by_user_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"))
    category: Mapped[TicketCategory] = mapped_column(enum(TicketCategory))
    title: Mapped[str]
    description: Mapped[str | None]
    status: Mapped[TicketStatus] = mapped_column(enum(TicketStatus), server_default="OPEN")
    resolved_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]


class TicketComment(OrganizationRecord):
    __tablename__ = "ticket_comments"
    __table_args__ = (
        same_organization("tickets", "ticket_id"),
        Index("ticket_comments_ticket_idx", "ticket_id", "created_at"),
    )

    ticket_id: Mapped[UUID]
    author_user_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"))
    author_role: Mapped[CommentAuthorRole] = mapped_column(enum(CommentAuthorRole))
    body: Mapped[str]


PARENTS = {
    "property_id": "properties",
    "tenant_id": "tenants",
    "lease_id": "leases",
    "payment_id": "payments",
    "expense_id": "expenses",
    "ticket_id": "tickets",
}


class Document(OrganizationRecord):
    """A file in private storage. It belongs to one parent, or to none while AI reads it."""

    __tablename__ = "documents"
    __table_args__ = (
        unique("organization_id", "id"),
        *(same_organization(table, column) for column, table in PARENTS.items()),
        *(
            Index(
                f"documents_{column.removesuffix('_id')}_idx",
                column,
                postgresql_where=text(f"{column} IS NOT NULL"),
            )
            for column in PARENTS
        ),
    )

    type: Mapped[DocumentType] = mapped_column(enum(DocumentType))
    status: Mapped[DocumentStatus] = mapped_column(enum(DocumentStatus), server_default="PENDING")
    property_id: Mapped[UUID | None]
    tenant_id: Mapped[UUID | None]
    lease_id: Mapped[UUID | None]
    payment_id: Mapped[UUID | None]
    expense_id: Mapped[UUID | None]
    ticket_id: Mapped[UUID | None]
    storage_path: Mapped[str] = mapped_column(unique=True)
    file_name: Mapped[str]
    mime_type: Mapped[str | None]
    size_bytes: Mapped[int | None]
    sha256: Mapped[str | None]
    uploaded_by_user_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"))


class DocumentReading(OrganizationRecord):
    __tablename__ = "document_readings"
    __table_args__ = (
        same_organization("documents", "document_id", ondelete="SET NULL (document_id)"),
        Index(
            "document_readings_one_running",
            "document_id",
            unique=True,
            postgresql_where=text("status = 'PROCESSING'"),
        ),
        Index("document_readings_month_idx", "organization_id", "created_at"),
        Index("document_readings_document_idx", "document_id"),
    )

    document_id: Mapped[UUID | None]
    kind: Mapped[ReadingKind] = mapped_column(enum(ReadingKind))
    status: Mapped[ReadingStatus] = mapped_column(enum(ReadingStatus), server_default="PROCESSING")
    extracted: Mapped[dict[str, Any] | None]
    changed_fields: Mapped[list[str] | None]
    failure_code: Mapped[str | None]
    model: Mapped[str]
    prompt_version: Mapped[str]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    requested_by_user_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"))
    confirmed_by_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("app.users.id"))
