from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import OrganizationRecord, Rate, enum, same_organization, unique
from app.models.enums import CostBearer, Currency, ExpenseCategory, PaymentMethod


class RentCharge(OrganizationRecord):
    __tablename__ = "rent_charges"
    __table_args__ = (
        unique("organization_id", "id"),
        unique("lease_id", "sequence"),
        same_organization("leases", "lease_id"),
        Index(
            "rent_charges_due_idx",
            "organization_id",
            "due_date",
            postgresql_where=text("voided_at IS NULL"),
        ),
        Index(
            "rent_charges_one_per_period",
            "lease_id",
            "period_start",
            unique=True,
            postgresql_where=text("voided_at IS NULL"),
        ),
    )

    lease_id: Mapped[UUID]
    sequence: Mapped[int] = mapped_column(SmallInteger)
    period_start: Mapped[date]
    period_end: Mapped[date]
    due_date: Mapped[date]
    amount: Mapped[Decimal]
    currency: Mapped[Currency] = mapped_column(enum(Currency))
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None]


class Payment(OrganizationRecord):
    __tablename__ = "payments"
    __table_args__ = (
        unique("organization_id", "id"),
        unique("organization_id", "receipt_number"),
        unique("organization_id", "idempotency_key"),
        same_organization("leases", "lease_id", "tenant_id", to=("id", "tenant_id")),
        Index("payments_received_idx", "organization_id", "received_on"),
        Index("payments_tenant_idx", "tenant_id"),
        Index("payments_lease_idx", "lease_id"),
    )

    tenant_id: Mapped[UUID]
    lease_id: Mapped[UUID]
    amount: Mapped[Decimal]
    currency: Mapped[Currency] = mapped_column(enum(Currency))
    method: Mapped[PaymentMethod] = mapped_column(enum(PaymentMethod))
    received_on: Mapped[date]
    exchange_rate: Mapped[Decimal | None] = mapped_column(Rate)
    reference: Mapped[str | None]
    receipt_number: Mapped[int]
    receipt_snapshot: Mapped[dict[str, Any]]
    idempotency_key: Mapped[UUID]
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None]


class PaymentAllocation(OrganizationRecord):
    """Which payment paid which charge. Counts only while neither is voided."""

    __tablename__ = "payment_allocations"
    __table_args__ = (
        same_organization("payments", "payment_id"),
        same_organization("rent_charges", "rent_charge_id"),
        Index("payment_allocations_payment_idx", "payment_id"),
        Index("payment_allocations_charge_idx", "rent_charge_id"),
    )

    payment_id: Mapped[UUID]
    rent_charge_id: Mapped[UUID]
    amount_in_charge_currency: Mapped[Decimal]
    amount_in_payment_currency: Mapped[Decimal]
    exchange_rate: Mapped[Decimal | None] = mapped_column(Rate)


class Expense(OrganizationRecord):
    __tablename__ = "expenses"
    __table_args__ = (
        unique("organization_id", "id"),
        same_organization("properties", "property_id"),
        Index("expenses_incurred_idx", "organization_id", "incurred_on"),
        Index("expenses_property_idx", "property_id"),
    )

    property_id: Mapped[UUID | None]
    building: Mapped[str | None]
    category: Mapped[ExpenseCategory] = mapped_column(enum(ExpenseCategory))
    borne_by: Mapped[CostBearer] = mapped_column(enum(CostBearer))
    amount: Mapped[Decimal]
    currency: Mapped[Currency] = mapped_column(enum(Currency))
    exchange_rate: Mapped[Decimal | None] = mapped_column(Rate)
    incurred_on: Mapped[date]
    vendor: Mapped[str | None]
    description: Mapped[str | None]
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None]


class ExchangeRate(OrganizationRecord):
    """LBP per 1 USD. Insert-only: a correction is a new row."""

    __tablename__ = "exchange_rates"
    __table_args__ = (
        Index(
            "exchange_rates_latest_idx",
            "organization_id",
            text("effective_date DESC"),
            text("created_at DESC"),
        ),
    )

    rate: Mapped[Decimal] = mapped_column(Rate)
    effective_date: Mapped[date]
    set_by_user_id: Mapped[UUID] = mapped_column(ForeignKey("app.users.id"))
