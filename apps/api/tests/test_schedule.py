from datetime import date
from itertools import pairwise

import pytest

from app.models.enums import PaymentFrequency
from app.modules.leases.schedule import add_months, periods, protected_end_date


def starts(start: str, end: str, frequency: PaymentFrequency) -> list[str]:
    found = periods(date.fromisoformat(start), date.fromisoformat(end), frequency)
    return [period.start.isoformat() for period in found]


@pytest.mark.parametrize(
    ("frequency", "expected"),
    [
        (PaymentFrequency.MONTHLY, [f"2026-{month:02}-01" for month in range(1, 13)]),
        (PaymentFrequency.QUARTERLY, ["2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01"]),
        (PaymentFrequency.SEMI_ANNUAL, ["2026-01-01", "2026-07-01"]),
        (PaymentFrequency.ANNUAL, ["2026-01-01"]),
    ],
)
def test_one_year_in_each_frequency(frequency: PaymentFrequency, expected: list[str]) -> None:
    assert starts("2026-01-01", "2026-12-31", frequency) == expected


def test_month_ends_do_not_drift() -> None:
    assert starts("2027-08-31", "2028-04-29", PaymentFrequency.MONTHLY) == [
        "2027-08-31",
        "2027-09-30",
        "2027-10-31",
        "2027-11-30",
        "2027-12-31",
        "2028-01-31",
        "2028-02-29",
        "2028-03-31",
    ]


@pytest.mark.parametrize("frequency", list(PaymentFrequency))
@pytest.mark.parametrize("start", ["2024-02-29", "2026-01-31", "2026-03-15", "2027-12-31"])
def test_periods_touch_without_gaps_or_overlaps(start: str, frequency: PaymentFrequency) -> None:
    first = date.fromisoformat(start)
    last = protected_end_date(first)
    found = list(periods(first, last, frequency))
    assert found[0].start == first
    assert found[-1].end == last
    assert all(period.is_complete for period in found)
    for before, after in pairwise(found):
        assert (after.start - before.end).days == 1


def test_a_short_last_period_is_marked() -> None:
    found = list(periods(date(2026, 6, 1), date(2026, 9, 15), PaymentFrequency.MONTHLY))
    assert [period.is_complete for period in found] == [True, True, True, False]
    assert (found[-1].start, found[-1].end) == (date(2026, 9, 1), date(2026, 9, 15))


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("2026-01-01", "2028-12-31"),
        ("2026-03-15", "2029-03-14"),
        ("2028-02-29", "2031-02-27"),
        ("2025-03-01", "2028-02-29"),
    ],
)
def test_protected_end_is_three_years_less_a_day(start: str, end: str) -> None:
    assert protected_end_date(date.fromisoformat(start)).isoformat() == end


def test_add_months_goes_back_too() -> None:
    assert add_months(date(2026, 1, 1), -11) == date(2025, 2, 1)
