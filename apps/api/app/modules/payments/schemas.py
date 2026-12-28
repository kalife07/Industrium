from datetime import date, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, Field, model_validator

from app.core.pagination import Page, PageRequest
from app.core.schemas import Input, Money, MoneyInput, Name, Output, Rate, RateInput
from app.models.enums import Currency, Locale, PaymentMethod
from app.modules.exchange_rates.schemas import RecordedDay
from app.modules.leases.schemas import PropertyRef, Reason, TenantRef


def _each_once(charges: list[UUID]) -> list[UUID]:
    if len(set(charges)) < len(charges):
        raise ValueError("The same charge is there twice")
    return charges


RentChargeIds = Annotated[
    list[UUID], Field(min_length=1, max_length=120), AfterValidator(_each_once)
]


class PaymentCreate(Input):
    lease_id: UUID
    amount: MoneyInput
    currency: Currency
    method: PaymentMethod
    received_on: RecordedDay
    exchange_rate: RateInput | None = Field(
        default=None,
        description="LBP per 1 USD. Needed for LBP, or for rent in the other currency",
    )
    confirm_rate: bool = Field(
        default=False, description="Accepts a rate more than 20% away from the usual one"
    )
    reference: Name | None = Field(default=None, description="Cheque or transfer number")
    rent_charge_ids: RentChargeIds | None = Field(
        default=None, description="Pays these, in this order, instead of the oldest unpaid rent"
    )
    receipt_locale: Locale | None = Field(default=None, description="The organization's by default")


class CreditUse(Input):
    lease_id: UUID | None = None
    rent_charge_ids: RentChargeIds | None = None
    exchange_rate: RateInput | None = Field(
        default=None, description="Only if a conversion is needed and the payment has no rate"
    )
    confirm_rate: bool = False

    @model_validator(mode="after")
    def one_choice(self) -> Self:
        if (self.lease_id is None) is (self.rent_charge_ids is None):
            raise ValueError("Give leaseId or rentChargeIds")
        return self


class PaymentVoid(Input):
    reason: Reason


class PaymentFilters(PageRequest):
    tenant_id: UUID | None = None
    lease_id: UUID | None = Field(
        default=None, description="Recorded for this lease, or used for its rent"
    )
    currency: Currency | None = None
    method: PaymentMethod | None = None
    received_from: RecordedDay | None = None
    received_to: RecordedDay | None = None
    voided: bool | None = None


class AllocationOut(Output):
    rent_charge_id: UUID
    lease_id: UUID
    period_start: date
    period_end: date
    amount_in_charge_currency: Money
    charge_currency: Currency
    amount_in_payment_currency: Money
    exchange_rate: Rate | None


class PlannedAllocation(AllocationOut):
    still_owed: Money = Field(description="Of this period afterwards, in the currency of the rent")


class PaymentPreview(Output):
    allocations: list[PlannedAllocation]
    credit_amount: Money


class PaymentLease(Output):
    id: UUID
    property: PropertyRef


class PaymentOut(Output):
    id: UUID
    receipt_number: int
    lease_id: UUID
    tenant_id: UUID
    lease: PaymentLease
    tenant: TenantRef
    amount: Money
    currency: Currency
    method: PaymentMethod
    received_on: date
    exchange_rate: Rate | None
    reference: str | None
    allocations: list[AllocationOut]
    credit_amount: Money | None = Field(description="Null when the payment is voided")
    voided_at: datetime | None
    void_reason: str | None
    created_at: datetime
    updated_at: datetime


class PaymentList(Page[PaymentOut]):
    pass
