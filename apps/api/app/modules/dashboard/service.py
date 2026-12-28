from collections.abc import Sequence
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import ColumnElement, Row, Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import (
    ExchangeRate,
    Lease,
    Payment,
    PaymentAllocation,
    Property,
    RentCharge,
    Tenant,
    Ticket,
)
from app.models.enums import Currency, LeaseStatus, PropertyStatus, TicketStatus
from app.models.views import rent_charge_balances as balances
from app.modules.dashboard.schemas import (
    Alerts,
    CombinedUsd,
    CurrentRate,
    EndingLease,
    EndingLeaseList,
    IncomeByMonth,
    LeaseCounts,
    MonthIncome,
    Occupancy,
    OverdueList,
    OverdueRent,
    RentTotals,
    Summary,
    TicketCounts,
)
from app.modules.leases.schedule import add_months
from app.modules.leases.schemas import LeaseRef, PropertyRef, TenantRef
from app.money.conversion import CENT, total_in_usd

ENDING_SOON = timedelta(days=90)
LIST_LIMIT = 50
ZERO = Decimal("0.00")


async def summary(
    session: AsyncSession, organization_id: UUID, start: date, end: date, today: date
) -> Summary:
    rate = await _current_rate(session, organization_id, today)
    rent = await _rent(session, organization_id, start, end, today)
    return Summary(
        from_date=start,
        to_date=end,
        exchange_rate=rate and CurrentRate.model_validate(rate),
        occupancy=await _occupancy(session, organization_id),
        rent=rent,
        combined_usd=CombinedUsd(
            collected=await _collected_in_usd(session, organization_id, start, end),
            outstanding=_owed_in_usd({row.currency: row.outstanding for row in rent}, rate),
            overdue=_owed_in_usd({row.currency: row.overdue for row in rent}, rate),
        ),
        leases=await _lease_counts(session, organization_id, today),
        tickets=await _ticket_counts(session, organization_id),
    )


async def _current_rate(
    session: AsyncSession, organization_id: UUID, today: date
) -> ExchangeRate | None:
    rate: ExchangeRate | None = await session.scalar(
        select(ExchangeRate)
        .where(
            ExchangeRate.organization_id == organization_id, ExchangeRate.effective_date <= today
        )
        .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.created_at.desc())
        .limit(1)
    )
    return rate


async def _occupancy(session: AsyncSession, organization_id: UUID) -> Occupancy:
    rows = await session.execute(
        select(Property.status, func.count())
        .where(Property.organization_id == organization_id)
        .group_by(Property.status)
    )
    count = {status: number for status, number in rows}
    rented = count.get(PropertyStatus.RENTED, 0)
    vacant = count.get(PropertyStatus.VACANT, 0)
    rentable = rented + vacant
    rate = (Decimal(rented) / rentable).quantize(CENT, ROUND_HALF_UP) if rentable else None
    return Occupancy(
        rented=rented,
        vacant=vacant,
        under_renovation=count.get(PropertyStatus.UNDER_RENOVATION, 0),
        rate=rate,
    )


async def _rent(
    session: AsyncSession, organization_id: UUID, start: date, end: date, today: date
) -> list[RentTotals]:
    in_period = balances.c.due_date.between(start, end)

    def total(column: ColumnElement[Decimal], condition: ColumnElement[bool]) -> ColumnElement:  # type: ignore[type-arg]
        return func.coalesce(func.sum(column).filter(condition), ZERO)

    rows = await session.execute(
        select(
            balances.c.currency,
            total(balances.c.amount, in_period),
            total(balances.c.paid_amount, in_period),
            total(balances.c.outstanding_amount, balances.c.due_date <= today),
            total(balances.c.outstanding_amount, balances.c.due_date < today),
        )
        .where(balances.c.organization_id == organization_id)
        .group_by(balances.c.currency)
    )
    totals = {currency: amounts for currency, *amounts in rows}
    result = []
    for currency in Currency:  # both currencies are always listed
        expected, collected, outstanding, overdue = totals.get(currency, [ZERO] * 4)
        result.append(
            RentTotals(
                currency=currency,
                expected=expected,
                collected=collected,
                outstanding=outstanding,
                overdue=overdue,
            )
        )
    return result


async def _collected_in_usd(
    session: AsyncSession, organization_id: UUID, start: date, end: date
) -> Decimal:
    """Money received for the period's charges. LBP counts at the rate saved on its payment."""
    rows = await session.execute(
        select(
            Payment.currency,
            Payment.exchange_rate,
            func.sum(PaymentAllocation.amount_in_payment_currency),
        )
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(RentCharge, RentCharge.id == PaymentAllocation.rent_charge_id)
        .where(
            PaymentAllocation.organization_id == organization_id,
            Payment.voided_at.is_(None),
            RentCharge.voided_at.is_(None),
            RentCharge.due_date.between(start, end),
        )
        .group_by(Payment.currency, Payment.exchange_rate)
    )
    usd = ZERO
    lbp: list[tuple[Decimal, Decimal]] = []
    for currency, rate, amount in rows:
        if currency is Currency.USD:
            usd += amount
        elif rate is not None:  # the database requires a rate on every LBP payment
            lbp.append((amount, rate))
    return total_in_usd(usd, lbp)


def _owed_in_usd(owed: dict[Currency, Decimal], rate: ExchangeRate | None) -> Decimal | None:
    if not owed[Currency.LBP]:
        return owed[Currency.USD]
    if rate is None:
        return None
    return total_in_usd(owed[Currency.USD], [(owed[Currency.LBP], rate.rate)])


def _needs_decision(organization_id: UUID, today: date) -> ColumnElement[bool]:
    """Active leases ending within 90 days or already past their end.

    Left out once a renewal has been activated: the landlord has already decided.
    """
    renewal = aliased(Lease)
    renewed = (
        select(renewal.id)
        .where(
            renewal.previous_lease_id == Lease.id,
            renewal.status.not_in([LeaseStatus.DRAFT, LeaseStatus.CANCELLED]),
        )
        .exists()
    )
    return and_(
        Lease.organization_id == organization_id,
        Lease.status == LeaseStatus.ACTIVE,
        Lease.end_date <= today + ENDING_SOON,
        ~renewed,
    )


async def _lease_counts(session: AsyncSession, organization_id: UUID, today: date) -> LeaseCounts:
    past_end = Lease.end_date < today
    row = (
        await session.execute(
            select(func.count().filter(~past_end), func.count().filter(past_end)).where(
                _needs_decision(organization_id, today)
            )
        )
    ).one()
    return LeaseCounts(ending_within_90_days=row[0], past_end=row[1])


async def _ticket_counts(session: AsyncSession, organization_id: UUID) -> TicketCounts:
    row = (
        await session.execute(
            select(
                func.count().filter(Ticket.status == TicketStatus.OPEN),
                func.count().filter(Ticket.status == TicketStatus.IN_PROGRESS),
            ).where(Ticket.organization_id == organization_id)
        )
    ).one()
    return TicketCounts(open=row[0], in_progress=row[1])


async def income_by_month(
    session: AsyncSession, organization_id: UUID, first: date, last: date, currency: Currency
) -> IncomeByMonth:
    """`first` and `last` are the first days of their months, both included."""
    month = func.to_char(balances.c.due_date, "YYYY-MM")
    rows = await session.execute(
        select(month, func.sum(balances.c.amount), func.sum(balances.c.paid_amount))
        .where(
            balances.c.organization_id == organization_id,
            balances.c.currency == currency,
            balances.c.due_date >= first,
            balances.c.due_date < add_months(last, 1),
        )
        .group_by(month)
    )
    totals = {name: (expected, collected) for name, expected, collected in rows}
    months = []
    day = first
    while day <= last:
        expected, collected = totals.get(f"{day:%Y-%m}", (ZERO, ZERO))
        months.append(MonthIncome(month=f"{day:%Y-%m}", expected=expected, collected=collected))
        day = add_months(day, 1)
    return IncomeByMonth(currency=currency, months=months)


async def alerts(session: AsyncSession, organization_id: UUID, today: date) -> Alerts:
    return Alerts(
        overdue=await _overdue(session, organization_id, today),
        ending_leases=await _ending_leases(session, organization_id, today),
    )


async def _overdue(session: AsyncSession, organization_id: UUID, today: date) -> OverdueList:
    late = (
        select(
            balances.c.lease_id,
            balances.c.currency,
            func.sum(balances.c.outstanding_amount).label("amount"),
            func.min(balances.c.due_date).label("oldest"),
        )
        .where(
            balances.c.organization_id == organization_id,
            balances.c.due_date < today,
            balances.c.outstanding_amount > 0,
        )
        .group_by(balances.c.lease_id, balances.c.currency)
        .subquery()
    )
    rows = await _limited(
        session,
        select(Lease, Tenant, Property, late.c.currency, late.c.amount, late.c.oldest)
        .join(late, late.c.lease_id == Lease.id)
        .join(Tenant, Tenant.id == Lease.tenant_id)
        .join(Property, Property.id == Lease.property_id)
        .where(Lease.organization_id == organization_id)
        .order_by(late.c.oldest, late.c.amount.desc(), Lease.id),
    )
    return OverdueList(
        total=_total(rows),
        items=[
            OverdueRent(
                tenant=TenantRef.model_validate(tenant),
                lease=LeaseRef.model_validate(lease),
                property=PropertyRef.model_validate(unit),
                currency=currency,
                overdue_amount=amount,
                oldest_due_date=oldest,
                days_overdue=(today - oldest).days,
            )
            for lease, tenant, unit, currency, amount, oldest, _ in rows
        ],
    )


async def _ending_leases(
    session: AsyncSession, organization_id: UUID, today: date
) -> EndingLeaseList:
    rows = await _limited(
        session,
        select(Lease, Tenant, Property)
        .join(Tenant, Tenant.id == Lease.tenant_id)
        .join(Property, Property.id == Lease.property_id)
        .where(_needs_decision(organization_id, today))
        .order_by(Lease.end_date, Lease.id),
    )
    return EndingLeaseList(
        total=_total(rows),
        items=[
            EndingLease(
                lease=LeaseRef.model_validate(lease),
                tenant=TenantRef.model_validate(tenant),
                property=PropertyRef.model_validate(unit),
                end_date=lease.end_date,
                protected_end_date=lease.protected_end_date,
                is_past_end=lease.end_date < today,
                # The tenant may stay beyond the agreed end, and that time isn't over yet.
                is_protected=lease.protected_end_date is not None
                and lease.protected_end_date > lease.end_date
                and lease.protected_end_date >= today,
            )
            for lease, tenant, unit, _ in rows
        ],
    )


async def _limited(session: AsyncSession, query: Select[*tuple[object, ...]]) -> Sequence[Row]:  # type: ignore[type-arg]
    """The first rows, each ending with the number of rows there are in all."""
    result = await session.execute(query.add_columns(func.count().over()).limit(LIST_LIMIT))
    return result.all()


def _total(rows: Sequence[Row]) -> int:  # type: ignore[type-arg]
    return rows[0][-1] if rows else 0
