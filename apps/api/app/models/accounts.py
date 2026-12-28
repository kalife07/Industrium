from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import OrganizationRecord, Record, enum
from app.models.enums import AccountStatus, Locale, Role


class Organization(Record):
    __tablename__ = "organizations"

    name: Mapped[str]
    name_ar: Mapped[str | None]
    phone: Mapped[str | None]
    address: Mapped[str | None]
    default_locale: Mapped[Locale] = mapped_column(enum(Locale), server_default="ar")
    next_receipt_number: Mapped[int] = mapped_column(server_default="1")
    ai_reading_enabled: Mapped[bool] = mapped_column(server_default="false")
    ai_monthly_reading_limit: Mapped[int] = mapped_column(server_default="100")
    status: Mapped[AccountStatus] = mapped_column(enum(AccountStatus), server_default="ACTIVE")


class User(Record):
    """Shares its ID with auth.users. That foreign key exists only in the migration."""

    __tablename__ = "users"
    __table_args__ = (Index("users_organization_idx", "organization_id"),)

    organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("app.organizations.id"))
    role: Mapped[Role] = mapped_column(enum(Role))
    full_name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str | None]
    locale: Mapped[Locale] = mapped_column(enum(Locale), server_default="ar")
    status: Mapped[AccountStatus] = mapped_column(enum(AccountStatus), server_default="ACTIVE")


class AuditLog(OrganizationRecord):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("audit_logs_entity_idx", "organization_id", "entity_type", "entity_id", "created_at"),
    )

    actor_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("app.users.id"))
    action: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[UUID]
    changes: Mapped[dict[str, Any] | None]
    request_id: Mapped[str | None]
