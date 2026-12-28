"""Lease dates. Everything is counted from the start date, so month ends never drift."""

from calendar import monthrange
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from app.models.enums import PaymentFrequency

ONE_DAY = timedelta(days=1)
PROTECTED_YEARS = 3
MONTHS_PER_PERIOD = {
    PaymentFrequency.MONTHLY: 1,
    PaymentFrequency.QUARTERLY: 3,
    PaymentFrequency.SEMI_ANNUAL: 6,
    PaymentFrequency.ANNUAL: 12,
}


@dataclass(frozen=True)
class Period:
    sequence: int
    start: date
    end: date
    is_complete: bool
    """False for a last period cut short by the end of the lease."""


def add_months(day: date, months: int) -> date:
    """Keeps the day of the month, or uses the last day when the month is shorter."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def protected_end_date(start: date) -> date:
    return add_months(start, PROTECTED_YEARS * 12) - ONE_DAY


def periods(start: date, end: date, frequency: PaymentFrequency) -> Iterator[Period]:
    step = MONTHS_PER_PERIOD[frequency]
    sequence = 1
    while (period_start := add_months(start, (sequence - 1) * step)) <= end:
        period_end = add_months(start, sequence * step) - ONE_DAY
        yield Period(sequence, period_start, min(period_end, end), period_end <= end)
        sequence += 1
