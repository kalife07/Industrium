from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Numeric, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import OrganizationRecord, enum, same_organization, unique
from app.models.enums import (
    Caza,
    Currency,
    IdDocumentType,
    LanguagePair,
    LeaseStatus,
    Locale,
    PaymentFrequency,
    PropertyStatus,
    PropertyType,
)


class Property(OrganizationRecord):
    __tablename__ = "properties"
    __table_args__ = (
        unique("organization_id", "id"),
        unique("organization_id", "reference"),
        Index("properties_status_idx", "organization_id", "status"),
    )

    type: Mapped[PropertyType] = mapped_column(enum(PropertyType))
    status: Mapped[PropertyStatus] = mapped_column(enum(PropertyStatus), server_default="VACANT")
    reference: Mapped[str | None]
    caza: Mapped[Caza] = mapped_column(enum(Caza))
    city: Mapped[str]
    neighborhood: Mapped[str | None]
    building: Mapped[str | None]
    floor: Mapped[str | None]
    area_m2: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    parking_spaces: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    has_storage: Mapped[bool] = mapped_column(server_default="false")
    owner_name: Mapped[str | None]
    owner_name_ar: Mapped[str | None]
    owner_phone: Mapped[str | None]
    cadastral_zone: Mapped[str | None]
    parcel_number: Mapped[str | None]
    section_number: Mapped[str | None]
    notes: Mapped[str | None]


class Tenant(OrganizationRecord):
    """The renter's profile. The customer account is an Organization."""

    __tablename__ = "tenants"
    __table_args__ = (
        unique("organization_id", "id"),
        unique("organization_id", "user_id"),
        Index("tenants_user_idx", "user_id"),
        Index("tenants_name_idx", "organization_id", "full_name"),
    )

    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("app.users.id"))
    full_name: Mapped[str]
    full_name_ar: Mapped[str | None]
    phone: Mapped[str]
    email: Mapped[str | None]
    nationality: Mapped[str | None]
    id_document_type: Mapped[IdDocumentType | None] = mapped_column(enum(IdDocumentType))
    id_document_number: Mapped[str | None]
    emergency_contact_name: Mapped[str | None]
    emergency_contact_phone: Mapped[str | None]
    archived_at: Mapped[datetime | None]


class TenantInvitation(OrganizationRecord):
    __tablename__ = "tenant_invitations"
    __table_args__ = (
        same_organization("tenants", "tenant_id", ondelete="CASCADE"),
        Index(
            "tenant_invitations_one_open",
            "tenant_id",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID]
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class Lease(OrganizationRecord):
    __tablename__ = "leases"
    __table_args__ = (
        unique("organization_id", "id"),
        unique("organization_id", "id", "tenant_id"),
        unique("organization_id", "id", "property_id", "tenant_id"),
        same_organization("properties", "property_id"),
        same_organization("tenants", "tenant_id"),
        same_organization(
            "leases",
            "previous_lease_id",
            "property_id",
            "tenant_id",
            to=("id", "property_id", "tenant_id"),
        ),
        Index(
            "leases_one_renewal",
            "previous_lease_id",
            unique=True,
            postgresql_where=text("status <> 'CANCELLED'"),
        ),
        Index("leases_status_end_idx", "organization_id", "status", "end_date"),
        Index("leases_property_idx", "property_id"),
        Index("leases_tenant_idx", "tenant_id"),
    )

    property_id: Mapped[UUID]
    tenant_id: Mapped[UUID]
    previous_lease_id: Mapped[UUID | None]
    status: Mapped[LeaseStatus] = mapped_column(enum(LeaseStatus), server_default="DRAFT")
    signed_on: Mapped[date | None]
    start_date: Mapped[date]
    end_date: Mapped[date]
    protected_end_date: Mapped[date | None]
    terminated_on: Mapped[date | None]
    is_seasonal: Mapped[bool] = mapped_column(server_default="false")
    rent_amount: Mapped[Decimal]
    currency: Mapped[Currency] = mapped_column(enum(Currency))
    payment_frequency: Mapped[PaymentFrequency] = mapped_column(enum(PaymentFrequency))
    final_period_amount: Mapped[Decimal | None]
    template_version: Mapped[str | None]
    language_pair: Mapped[LanguagePair | None] = mapped_column(enum(LanguagePair))
    prevailing_language: Mapped[Locale | None] = mapped_column(enum(Locale))
    ended_by_renewal: Mapped[bool] = mapped_column(server_default="false")
    """The app closed it when the renewal started. Cancelling that renewal opens it again."""
    notes: Mapped[str | None]


class LeaseCustomRent(OrganizationRecord):
    """Replaces the lease's rent in whole payment periods, in the lease's currency.

    The database also refuses two for the same day, and changes once the lease isn't a draft.
    """

    __tablename__ = "lease_custom_rents"
    __table_args__ = (same_organization("leases", "lease_id"),)

    lease_id: Mapped[UUID]
    start_date: Mapped[date]
    end_date: Mapped[date]
    amount: Mapped[Decimal]


class LeaseRentChange(OrganizationRecord):
    """Another rent, agreed while the lease was active. The latest one counts for a period."""

    __tablename__ = "lease_rent_changes"
    __table_args__ = (unique("lease_id", "sequence"), same_organization("leases", "lease_id"))

    lease_id: Mapped[UUID]
    sequence: Mapped[int] = mapped_column(SmallInteger)
    start_date: Mapped[date]
    end_date: Mapped[date]
    amount: Mapped[Decimal]
    agreed_on: Mapped[date]
    note: Mapped[str | None]
