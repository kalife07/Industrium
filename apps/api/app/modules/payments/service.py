"""Money received. See docs/database.md, section 6.

Everything that records, uses or voids a payment first locks the row of its organization, so in one
organization these happen one after the other. Then come the leases, which keeps their rent from
changing meanwhile.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import ApiError, conflict, invalid, not_found, refused
from app.core.pagination import fetch_page
from app.models import (
    Lease,
    Organization,
    Payment,
    PaymentAllocation,
    Property,
    RentCharge,
    Tenant,
)
from app.models.enums import Currency, LeaseStatus
from app.models.views import payment_balances, rent_charge_balances
from app.modules.exchange_rates.service import refuse_unusual
from app.modules.leases.schemas import PropertyRef, TenantRef
from app.modules.payments import receipts
from app.modules.payments.schemas import (
    AllocationOut,
    CreditUse,
    PaymentCreate,
    PaymentFilters,
    PaymentLease,
    PaymentList,
    PaymentOut,
    PaymentPreview,
    PaymentVoid,
    PlannedAllocation,
)
from app.money.allocation import Owed, RateMissingError, Share, allocate
from app.pdf.templates.receipt_v1 import PaidPeriod

PAYABLE = {LeaseStatus.ACTIVE, LeaseStatus.ENDED, LeaseStatus.TERMINATED}


@dataclass(frozen=True)
class Plan:
    """What a payment would pay."""

    lines: list[tuple[RentCharge, Share]]
    credit: Decimal


# ---- reading ----


async def find(
    session: AsyncSession, organization_id: UUID, filters: PaymentFilters
) -> PaymentList:
    query = _with_links(organization_id)
    for column, value in (
        (Payment.tenant_id, filters.tenant_id),
        (Payment.currency, filters.currency),
        (Payment.method, filters.method),
    ):
        if value is not None:
            query = query.where(column == value)
    if filters.received_from:
        query = query.where(Payment.received_on >= filters.received_from)
    if filters.received_to:
        query = query.where(Payment.received_on <= filters.received_to)
    if filters.lease_id:
        used = (
            select(PaymentAllocation.id)
            .join(RentCharge, RentCharge.id == PaymentAllocation.rent_charge_id)
            .where(
                PaymentAllocation.payment_id == Payment.id, RentCharge.lease_id == filters.lease_id
            )
        )
        query = query.where(sa.or_(Payment.lease_id == filters.lease_id, used.exists()))
    if filters.voided is not None:
        query = query.where(Payment.voided_at.is_not(None) == filters.voided)
    rows, meta = await fetch_page(session, query.order_by(Payment.receipt_number.desc()), filters)
    return PaymentList(data=await _outputs(session, rows), meta=meta)


async def get(session: AsyncSession, organization_id: UUID, payment_id: UUID) -> PaymentOut:
    rows = await session.execute(
        _with_links(organization_id).where(Payment.id == payment_id),
        execution_options={"populate_existing": True},
    )
    found = await _outputs(session, rows.all())
    if not found:
        raise not_found()
    return found[0]


def _with_links(organization_id: UUID) -> sa.Select[Payment, Tenant, Property, Decimal | None]:
    return (
        select(Payment, Tenant, Property, payment_balances.c.credit_amount)
        .join(Tenant, Tenant.id == Payment.tenant_id)
        .join(Lease, Lease.id == Payment.lease_id)
        .join(Property, Property.id == Lease.property_id)
        .outerjoin(payment_balances, payment_balances.c.payment_id == Payment.id)
        .where(Payment.organization_id == organization_id)
    )


async def _outputs(session: AsyncSession, rows: Sequence[Sequence[Any]]) -> list[PaymentOut]:
    paid: defaultdict[UUID, list[AllocationOut]] = defaultdict(list)
    for share, charge in await session.execute(
        select(PaymentAllocation, RentCharge)
        .join(RentCharge, RentCharge.id == PaymentAllocation.rent_charge_id)
        .where(
            PaymentAllocation.payment_id.in_([row[0].id for row in rows]),
            RentCharge.voided_at.is_(None),  # what was paid on those is credit again
        )
        .order_by(RentCharge.period_start, PaymentAllocation.created_at, PaymentAllocation.id)
    ):
        paid[share.payment_id].append(
            AllocationOut(
                rent_charge_id=charge.id,
                lease_id=charge.lease_id,
                period_start=charge.period_start,
                period_end=charge.period_end,
                amount_in_charge_currency=share.amount_in_charge_currency,
                charge_currency=charge.currency,
                amount_in_payment_currency=share.amount_in_payment_currency,
                exchange_rate=share.exchange_rate,
            )
        )
    return [
        PaymentOut(
            id=payment.id,
            receipt_number=payment.receipt_number,
            lease_id=payment.lease_id,
            tenant_id=payment.tenant_id,
            lease=PaymentLease(id=payment.lease_id, property=PropertyRef.model_validate(unit)),
            tenant=TenantRef.model_validate(tenant),
            amount=payment.amount,
            currency=payment.currency,
            method=payment.method,
            received_on=payment.received_on,
            exchange_rate=payment.exchange_rate,
            reference=payment.reference,
            allocations=paid[payment.id],
            credit_amount=credit,
            voided_at=payment.voided_at,
            void_reason=payment.void_reason,
            created_at=payment.created_at,
            updated_at=payment.updated_at,
        )
        for payment, tenant, unit, credit in rows
    ]


# ---- recording ----


async def preview(
    session: AsyncSession, landlord: LandlordAccount, data: PaymentCreate, today: date
) -> PaymentPreview:
    lease = await _payable_lease(session, landlord.organization.id, data.lease_id)
    plan = await _plan_payment(session, lease, data, today)
    return PaymentPreview(
        allocations=[
            PlannedAllocation(
                rent_charge_id=charge.id,
                lease_id=charge.lease_id,
                period_start=charge.period_start,
                period_end=charge.period_end,
                amount_in_charge_currency=share.in_charge_currency,
                charge_currency=charge.currency,
                amount_in_payment_currency=share.in_payment_currency,
                exchange_rate=share.rate,
                still_owed=share.charge.amount - share.in_charge_currency,
            )
            for charge, share in plan.lines
        ],
        credit_amount=plan.credit,
    )


async def create(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    data: PaymentCreate,
    key: UUID,
    today: date,
) -> tuple[PaymentOut, bool]:
    """Also returns whether it is new, or the same payment sent again."""
    organization = landlord.organization
    number = await _lock_receipts(session, organization.id)
    sent = _as_sent(data)
    first: Payment | None = await session.scalar(
        select(Payment).where(
            Payment.organization_id == organization.id, Payment.idempotency_key == key
        )
    )
    if first is not None:
        if first.receipt_snapshot.get("sent") != sent:
            raise conflict(
                "IDEMPOTENCY_KEY_REUSED",
                "This key already recorded another payment.",
                paymentId=str(first.id),
            )
        return await get(session, organization.id, first.id), False

    lease = await _payable_lease(session, organization.id, data.lease_id, lock=True)
    plan = await _plan_payment(session, lease, data, today)
    payment = Payment(
        id=uuid4(),
        organization_id=organization.id,
        tenant_id=lease.tenant_id,
        lease_id=lease.id,
        amount=data.amount,
        currency=data.currency,
        method=data.method,
        received_on=data.received_on,
        exchange_rate=data.exchange_rate,
        reference=data.reference,
        receipt_number=number,
        idempotency_key=key,
    )
    unit, tenant = (
        await session.execute(
            select(Property, Tenant)
            .join(Tenant, Tenant.organization_id == Property.organization_id)
            .where(Property.id == lease.property_id, Tenant.id == lease.tenant_id)
        )
    ).one()
    receipt = receipts.compose(
        payment, organization, unit, tenant, _periods(plan), plan.credit, data.receipt_locale
    )
    payment.receipt_snapshot = {"receipt": receipt.model_dump(mode="json"), "sent": sent}
    await session.execute(
        sa.update(Organization)
        .where(Organization.id == organization.id)
        .values(next_receipt_number=number + 1),
        execution_options={"synchronize_session": False},
    )
    session.add(payment)
    await session.flush()
    await _save_shares(session, payment, plan)
    await _record(
        session,
        request,
        landlord,
        "PAYMENT_RECORDED",
        payment.id,
        {
            "receipt_number": number,
            "amount": str(data.amount),
            "currency": data.currency.value,
            "exchange_rate": data.exchange_rate and str(data.exchange_rate),
        },
    )
    return await get(session, organization.id, payment.id), True


async def _lock_receipts(session: AsyncSession, organization_id: UUID) -> int:
    """The next receipt number, which nobody else can take until this request ends."""
    number: int | None = await session.scalar(
        select(Organization.next_receipt_number)
        .where(Organization.id == organization_id)
        .with_for_update(key_share=True)  # other records may still be added meanwhile
    )
    if number is None:
        raise not_found()
    return number


def _as_sent(data: PaymentCreate) -> dict[str, Any]:
    """To recognize the same payment. 500 and 500.00 are the same amount."""
    sent = data.model_dump(mode="json", exclude={"confirm_rate"})
    sent["amount"] = f"{data.amount:.2f}"
    sent["exchange_rate"] = data.exchange_rate and f"{data.exchange_rate:.4f}"
    return sent


async def _payable_lease(
    session: AsyncSession, organization_id: UUID, lease_id: UUID, *, lock: bool = False
) -> Lease:
    query = select(Lease).where(Lease.organization_id == organization_id, Lease.id == lease_id)
    lease: Lease | None = await session.scalar(query.with_for_update(read=True) if lock else query)
    if lease is None:
        raise not_found()
    if lease.status not in PAYABLE:
        raise conflict("LEASE_NOT_PAYABLE", "This lease was never activated, or was cancelled.")
    return lease


async def _plan_payment(
    session: AsyncSession, lease: Lease, data: PaymentCreate, today: date
) -> Plan:
    if data.currency is Currency.LBP and data.amount % 1:
        raise invalid("amount", "LBP_WITH_DECIMALS")
    if data.received_on > today:
        raise invalid("receivedOn", "IN_FUTURE")
    if data.currency is Currency.LBP and data.exchange_rate is None:
        raise _rate_required()
    if data.exchange_rate and not data.confirm_rate:
        await refuse_unusual(
            session, lease.organization_id, data.exchange_rate, data.received_on, today
        )
    charges = await _unpaid(
        session, lease.organization_id, lease.tenant_id, lease.id, data.rent_charge_ids
    )
    return _plan(data.amount, data.currency, data.exchange_rate, charges)


def _rate_required() -> ApiError:
    return refused("EXCHANGE_RATE_REQUIRED", "Enter how many LBP one USD was worth.")


def _plan(
    amount: Decimal,
    currency: Currency,
    rate: Decimal | None,
    charges: list[tuple[RentCharge, Decimal]],
) -> Plan:
    owed = [Owed(charge.id, left, charge.currency) for charge, left in charges]
    try:
        shares, credit = allocate(amount, currency, rate, owed)
    except RateMissingError:
        raise _rate_required() from None
    by_id = {charge.id: charge for charge, _ in charges}
    return Plan([(by_id[share.charge.charge_id], share) for share in shares], credit)


async def _unpaid(
    session: AsyncSession,
    organization_id: UUID,
    tenant_id: UUID,
    lease_id: UUID | None,
    chosen: list[UUID] | None,
) -> list[tuple[RentCharge, Decimal]]:
    """The lease's rent that isn't paid in full, oldest first. Or the chosen charges, in their
    order, which may belong to any lease of this tenant."""
    balance = rent_charge_balances.c
    query = (
        select(RentCharge, balance.outstanding_amount)
        .join(rent_charge_balances, balance.rent_charge_id == RentCharge.id)
        .join(Lease, Lease.id == RentCharge.lease_id)
        .where(
            RentCharge.organization_id == organization_id,
            Lease.tenant_id == tenant_id,
            balance.outstanding_amount > 0,
        )
        .order_by(RentCharge.due_date, RentCharge.sequence)
    )
    if chosen is None:
        rows = await session.execute(query.where(RentCharge.lease_id == lease_id))
        return [(charge, left) for charge, left in rows]

    theirs = select(RentCharge.lease_id).where(RentCharge.id.in_(chosen))
    await session.execute(
        select(Lease.id)
        .where(Lease.organization_id == organization_id, Lease.id.in_(theirs))
        .order_by(Lease.id)
        .with_for_update(read=True)
    )
    rows = await session.execute(query.where(RentCharge.id.in_(chosen)))
    found = {charge.id: (charge, left) for charge, left in rows}
    for charge_id in chosen:
        if charge_id not in found:
            raise conflict(
                "CHARGE_NOT_PAYABLE",
                "This rent is paid, was cancelled, or isn't this tenant's.",
                rentChargeId=str(charge_id),
            )
    return [found[charge_id] for charge_id in chosen]


def _periods(plan: Plan) -> Iterable[PaidPeriod]:
    for charge, share in plan.lines:
        yield PaidPeriod(
            period_start=charge.period_start,
            period_end=charge.period_end,
            currency=charge.currency,
            amount=share.in_charge_currency,
            amount_paid=share.in_payment_currency,
            still_owed=share.charge.amount - share.in_charge_currency,
        )


async def _save_shares(session: AsyncSession, payment: Payment, plan: Plan) -> None:
    session.add_all(
        PaymentAllocation(
            organization_id=payment.organization_id,
            payment_id=payment.id,
            rent_charge_id=charge.id,
            amount_in_charge_currency=share.in_charge_currency,
            amount_in_payment_currency=share.in_payment_currency,
            exchange_rate=share.rate,
        )
        for charge, share in plan.lines
    )
    await session.flush()


# ---- afterwards ----


async def use_credit(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    payment_id: UUID,
    data: CreditUse,
    today: date,
) -> PaymentOut:
    organization_id = landlord.organization.id
    payment = await _valid_payment(session, organization_id, payment_id)
    credit = await session.scalar(
        select(payment_balances.c.credit_amount).where(payment_balances.c.payment_id == payment.id)
    )
    if not credit:
        raise conflict("NO_CREDIT_LEFT", "All of this payment is used.")
    if payment.exchange_rate and data.exchange_rate:
        raise invalid("exchangeRate", "ALREADY_SET")
    if data.exchange_rate and not data.confirm_rate:
        await refuse_unusual(session, organization_id, data.exchange_rate, today, today)
    if data.lease_id:
        lease = await _payable_lease(session, organization_id, data.lease_id, lock=True)
        if lease.tenant_id != payment.tenant_id:
            raise conflict("LEASE_NOT_PAYABLE", "This lease is another tenant's.")
    charges = await _unpaid(
        session, organization_id, payment.tenant_id, data.lease_id, data.rent_charge_ids
    )
    if not charges:
        raise conflict("CHARGE_NOT_PAYABLE", "All rent of this lease is paid.")
    rate = payment.exchange_rate or data.exchange_rate
    plan = _plan(credit, payment.currency, rate, charges)
    if not plan.lines:
        raise conflict("NO_CREDIT_LEFT", "What is left is worth less than a cent.")
    await _save_shares(session, payment, plan)
    details = {"used": str(credit - plan.credit), "left": str(plan.credit)}
    await _record(session, request, landlord, "PAYMENT_CREDIT_USED", payment.id, details)
    return await get(session, organization_id, payment.id)


async def void(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    payment_id: UUID,
    data: PaymentVoid,
) -> PaymentOut:
    """What it paid is owed again. The receipt number stays used."""
    payment = await _valid_payment(session, landlord.organization.id, payment_id)
    payment.voided_at, payment.void_reason = datetime.now(UTC), data.reason
    await session.flush()
    await _record(session, request, landlord, "PAYMENT_VOIDED", payment.id, {"reason": data.reason})
    return await get(session, landlord.organization.id, payment.id)


async def _valid_payment(session: AsyncSession, organization_id: UUID, payment_id: UUID) -> Payment:
    await _lock_receipts(session, organization_id)
    payment: Payment | None = await session.scalar(
        select(Payment).where(Payment.organization_id == organization_id, Payment.id == payment_id)
    )
    if payment is None:
        raise not_found()
    if payment.voided_at is not None:
        raise conflict("PAYMENT_VOIDED", "This payment was cancelled.")
    return payment


async def _record(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    action: str,
    payment_id: UUID,
    changes: dict[str, Any],
) -> None:
    await audit.record(
        session,
        request,
        organization_id=landlord.organization.id,
        actor_user_id=landlord.user.id,
        action=action,
        entity_type="payment",
        entity_id=payment_id,
        changes=changes,
    )
