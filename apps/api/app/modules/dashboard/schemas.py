from datetime import date
from uuid import UUID

from app.core.schemas import Money, Output
from app.models.enums import Currency, PropertyType


class CurrentRate(Output):
    rate: Money
    effective_date: date


class Occupancy(Output):
    rented: int
    vacant: int
    under_renovation: int
    rate: Money | None
    """Rented ÷ (all units - units under renovation), or null when there is nothing to rent."""


class RentTotals(Output):
    currency: Currency
    expected: Money
    collected: Money
    outstanding: Money
    overdue: Money


class CombinedUsd(Output):
    collected: Money
    outstanding: Money | None
    overdue: Money | None


class LeaseCounts(Output):
    ending_within_90_days: int
    past_end: int


class TicketCounts(Output):
    open: int
    in_progress: int


class Summary(Output):
    from_date: date
    to_date: date
    exchange_rate: CurrentRate | None
    occupancy: Occupancy
    rent: list[RentTotals]
    combined_usd: CombinedUsd
    leases: LeaseCounts
    tickets: TicketCounts


class MonthIncome(Output):
    month: str
    expected: Money
    collected: Money


class IncomeByMonth(Output):
    currency: Currency
    months: list[MonthIncome]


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


class OverdueRent(Output):
    tenant: TenantRef
    lease: LeaseRef
    property: PropertyRef
    currency: Currency
    overdue_amount: Money
    oldest_due_date: date
    days_overdue: int


class EndingLease(Output):
    lease: LeaseRef
    tenant: TenantRef
    property: PropertyRef
    end_date: date
    protected_end_date: date | None
    is_past_end: bool
    is_protected: bool


class OverdueList(Output):
    total: int
    items: list[OverdueRent]


class EndingLeaseList(Output):
    total: int
    items: list[EndingLease]


class Alerts(Output):
    overdue: OverdueList
    ending_leases: EndingLeaseList
