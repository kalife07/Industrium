from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.core.pagination import Page, PageRequest
from app.core.schemas import Input, Money, MoneyInput, Notes, Output, ShortText, not_sent
from app.models.enums import (
    Currency,
    LanguagePair,
    LeaseStatus,
    Locale,
    PaymentFrequency,
    PropertyType,
)

# Far enough for any lease, and keeps a typing mistake such as 20026 out of the date arithmetic.
Day = Annotated[date, Field(le=date(2100, 12, 31))]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class CustomRent(Input):
    """Another rent for some whole payment periods: from the first day of one to the last day of
    the same or a later one."""

    start_date: Day
    end_date: Day
    amount: MoneyInput = Field(description="Per payment period")


CustomRents = Annotated[list[CustomRent], Field(max_length=120)]


class LeaseCreate(Input):
    property_id: UUID
    tenant_id: UUID
    start_date: Day
    end_date: Day
    signed_on: Day | None = None
    is_seasonal: bool
    rent_amount: MoneyInput = Field(description="Per payment period")
    currency: Currency
    payment_frequency: PaymentFrequency
    final_period_amount: MoneyInput | None = None
    custom_rents: CustomRents = Field(default_factory=list)
    notes: Notes | None = None


class LeaseUpdate(Input):
    property_id: UUID = Field(default_factory=not_sent)
    tenant_id: UUID = Field(default_factory=not_sent)
    start_date: Day = Field(default_factory=not_sent)
    end_date: Day = Field(default_factory=not_sent)
    signed_on: Day | None = None
    is_seasonal: bool = Field(default_factory=not_sent)
    rent_amount: MoneyInput = Field(default_factory=not_sent)
    currency: Currency = Field(default_factory=not_sent)
    payment_frequency: PaymentFrequency = Field(default_factory=not_sent)
    final_period_amount: MoneyInput | None = None
    custom_rents: CustomRents = Field(default_factory=not_sent, description="Replaces them all")
    notes: Notes | None = None


class LeaseRenew(Input):
    """What is left out is copied from the old lease, except amounts for only some of its
    periods."""

    end_date: Day
    rent_amount: MoneyInput
    start_date: Day = Field(
        default_factory=not_sent, description="The day after the old lease, unless given"
    )
    signed_on: Day | None = None
    currency: Currency = Field(default_factory=not_sent)
    payment_frequency: PaymentFrequency = Field(default_factory=not_sent)
    final_period_amount: MoneyInput | None = None
    custom_rents: CustomRents = Field(default_factory=list)
    notes: Notes | None = None


class LeaseActivate(Input):
    signed_on: Day | None = None
    charges_from: Day | None = Field(
        default=None, description="Periods that start earlier were settled outside the app"
    )


class LeaseEnd(Input):
    confirm_protected_period: bool = False


class LeaseTerminate(Input):
    terminated_on: Day
    reason: Reason
    confirm_protected_period: bool = False


class LeaseCancel(Input):
    reason: Reason


class RentChange(Input):
    start_date: Day = Field(description="First day of a payment period that hasn't started")
    end_date: Day | None = Field(
        default=None, description="Last day of a payment period. Until the end when left out"
    )
    amount: MoneyInput = Field(description="Per payment period")
    agreed_on: Day = Field(description="When the tenant agreed")
    note: ShortText | None = None


class ContractRequest(Input):
    language_pair: LanguagePair
    prevailing_language: Locale

    @model_validator(mode="after")
    def prevailing_is_in_pair(self) -> Self:
        if self.prevailing_language.value.upper() not in self.language_pair.value.split("_"):
            raise ValueError("The prevailing language must be one of the two")
        return self


class LeaseFilters(PageRequest):
    status: LeaseStatus | None = None
    property_id: UUID | None = None
    tenant_id: UUID | None = None
    ends_before: Day | None = None


class ScheduleFilters(Input):
    charges_from: Day | None = None


class TenantRef(Output):
    id: UUID
    full_name: str


class PropertyRef(Output):
    id: UUID
    type: PropertyType
    reference: str | None
    city: str
    building: str | None
    floor: str | None


class LeaseRef(Output):
    id: UUID


class LeaseWarning(StrEnum):
    ENDS_INSIDE_PROTECTED_PERIOD = "ENDS_INSIDE_PROTECTED_PERIOD"
    RENT_CHANGED_INSIDE_PROTECTED_PERIOD = "RENT_CHANGED_INSIDE_PROTECTED_PERIOD"
    RENT_RISES_INSIDE_PROTECTED_PERIOD = "RENT_RISES_INSIDE_PROTECTED_PERIOD"
    REGISTRATION_NEEDED = "REGISTRATION_NEEDED"
    PAST_AGREED_END = "PAST_AGREED_END"


class LeaseTerms(Output):
    """The columns of the lease itself."""

    id: UUID
    status: LeaseStatus
    property_id: UUID
    tenant_id: UUID
    previous_lease_id: UUID | None
    start_date: date
    end_date: date
    signed_on: date | None
    protected_end_date: date | None
    terminated_on: date | None
    is_seasonal: bool
    rent_amount: Money
    currency: Currency
    payment_frequency: PaymentFrequency
    final_period_amount: Money | None
    template_version: str | None
    language_pair: LanguagePair | None
    prevailing_language: Locale | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class CustomRentOut(Output):
    start_date: date
    end_date: date
    amount: Money


class RentChangeOut(Output):
    start_date: date
    end_date: date
    until_end: bool = Field(description="It lasts as long as the lease")
    amount: Money
    agreed_on: date
    note: str | None


class LeaseOut(LeaseTerms):
    property: PropertyRef
    tenant: TenantRef
    renewal_lease_id: UUID | None
    custom_rents: list[CustomRentOut]
    rent_changes: list[RentChangeOut] = Field(description="In the order they were agreed")
    current_rent_amount: Money = Field(description="Of today's period, or the nearest one")
    next_period_start: date | None = Field(
        description="The first day a rent change can start on. Null when there is none"
    )
    yearly_rent: Money | None = Field(description="Null when some periods have another rent")
    contract_document_id: UUID | None
    has_payments: bool = Field(description="Valid ones. Then the lease can't be cancelled")
    warnings: list[LeaseWarning]


class LeaseList(Page[LeaseOut]):
    pass


class PlannedCharge(Output):
    sequence: int
    period_start: date
    period_end: date
    due_date: date
    amount: Money


class SchedulePreview(Output):
    currency: Currency
    total: Money
    charges: list[PlannedCharge]


class PaymentStatus(StrEnum):
    UNPAID = "UNPAID"
    PARTIAL = "PARTIAL"
    PAID = "PAID"


class RentChargeOut(Output):
    """The four calculated fields are null on a voided charge."""

    id: UUID
    lease_id: UUID
    sequence: int
    period_start: date
    period_end: date
    due_date: date
    amount: Money
    currency: Currency
    paid_amount: Money | None
    outstanding_amount: Money | None
    payment_status: PaymentStatus | None
    is_overdue: bool | None
    voided_at: datetime | None
    void_reason: str | None


class RentChargeList(Page[RentChargeOut]):
    pass
