from datetime import date, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.core.pagination import Page, PageRequest
from app.core.schemas import Input, Money, Name, Output, Phone, not_sent
from app.models.enums import Currency, IdDocumentType, PropertyType

Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$"),
]
Country = Annotated[
    str, StringConstraints(pattern=r"^[A-Z]{2}$"), Field(examples=["LB"], description="ISO 3166")
]
IdNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class OptionalDetails(Input):
    full_name_ar: Name | None = None
    email: Email | None = None
    nationality: Country | None = None
    id_document_type: IdDocumentType | None = None
    id_document_number: IdNumber | None = None
    emergency_contact_name: Name | None = None
    emergency_contact_phone: Phone | None = None

    @model_validator(mode="after")
    def complete_id_document(self) -> Self:
        pair = {"id_document_type", "id_document_number"}
        if len(pair & self.model_fields_set) == 1 or (self.id_document_type is None) != (
            self.id_document_number is None
        ):
            raise ValueError("Send the ID type and number together")
        return self


class TenantCreate(OptionalDetails):
    full_name: Name
    phone: Phone


class TenantUpdate(OptionalDetails):
    full_name: Name = Field(default_factory=not_sent)
    phone: Phone = Field(default_factory=not_sent)


class TenantFilters(PageRequest):
    q: str | None = Field(default=None, max_length=200)
    archived: bool = Field(default=False, description="Only archived tenants, instead of none")


class LeasedProperty(Output):
    id: UUID
    type: PropertyType
    reference: str | None
    building: str | None
    city: str


class TenantLease(Output):
    id: UUID
    end_date: date
    property: LeasedProperty


class TenantProfile(Output):
    id: UUID
    full_name: str
    full_name_ar: str | None
    phone: str
    email: str | None
    nationality: str | None
    id_document_type: IdDocumentType | None
    id_document_number: str | None
    emergency_contact_name: str | None
    emergency_contact_phone: str | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TenantOut(TenantProfile):
    current_leases: list[TenantLease]


class TenantList(Page[TenantOut]):
    """ID numbers are masked here."""


class Balance(Output):
    currency: Currency
    outstanding: Money
    overdue: Money
    credit: Money


class TenantDetails(TenantOut):
    has_leases: bool = Field(description="Ever, drafts included. If so, they can't be deleted.")
    balances: list[Balance]
