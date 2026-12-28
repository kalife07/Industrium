"""Figures are checked by hand for 15 June 2026, the "today" of these tests."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.models import (
    Base,
    ExchangeRate,
    Lease,
    Payment,
    PaymentAllocation,
    Property,
    RentCharge,
    Tenant,
    Ticket,
)
from app.models.enums import (
    Caza,
    Currency,
    LeaseStatus,
    PaymentFrequency,
    PaymentMethod,
    PropertyStatus,
    PropertyType,
    TicketCategory,
    TicketStatus,
)
from app.modules.leases.schedule import protected_end_date
from tests.db.conftest import Person

Save = Callable[..., None]
VOIDED = {"voided_at": datetime(2026, 6, 2, tzinfo=UTC), "void_reason": "mistake"}


class Books:
    """Builds rows for one organization. IDs are made up front, so rows can point to each other."""

    def __init__(self, person: Person) -> None:
        self.organization = UUID(person.get("/me").json()["organization"]["id"])
        self.user = person.user
        self.rows: list[Base] = []
        self.receipts = 0

    def add[T: Base](self, row: T) -> T:
        self.rows.append(row)
        return row

    def unit(self, status: PropertyStatus = PropertyStatus.RENTED) -> Property:
        return self.add(
            Property(
                id=uuid4(),
                organization_id=self.organization,
                type=PropertyType.APARTMENT,
                status=status,
                caza=Caza.METN,
                city="Dbayeh",
            )
        )

    def lease(
        self,
        name: str,
        end: str = "2026-12-31",
        start: str = "2026-01-01",
        currency: Currency = Currency.USD,
        status: LeaseStatus = LeaseStatus.ACTIVE,
        renews: Lease | None = None,
    ) -> Lease:
        tenant = Tenant(
            id=uuid4(),
            organization_id=self.organization,
            full_name=name,
            phone="+96170000000",
        )
        if renews is None:
            self.add(tenant)
        first = date.fromisoformat(start)
        return self.add(
            Lease(
                id=uuid4(),
                organization_id=self.organization,
                property_id=renews.property_id if renews else self.unit().id,
                tenant_id=renews.tenant_id if renews else tenant.id,
                previous_lease_id=renews.id if renews else None,
                status=status,
                signed_on=first,
                start_date=first,
                end_date=date.fromisoformat(end),
                protected_end_date=protected_end_date(first),
                rent_amount=Decimal(500),
                currency=currency,
                payment_frequency=PaymentFrequency.MONTHLY,
            )
        )

    def charge(self, lease: Lease, due: str, amount: int, **void: Any) -> RentCharge:
        day = date.fromisoformat(due)
        sequence = 1 + sum(isinstance(r, RentCharge) and r.lease_id == lease.id for r in self.rows)
        return self.add(
            RentCharge(
                id=uuid4(),
                organization_id=self.organization,
                lease_id=lease.id,
                sequence=sequence,
                period_start=day,
                period_end=day,
                due_date=day,
                amount=Decimal(amount),
                currency=lease.currency,
                **void,
            )
        )

    def pay(
        self,
        lease: Lease,
        charge: RentCharge,
        amount: int,
        rate: int | None = None,
        paid: str | None = None,
    ) -> None:
        """`rate` makes it an LBP payment, and `paid` is what it covers in the charge's currency."""
        self.receipts += 1
        currency = Currency.USD if rate is None else Currency.LBP
        payment = self.add(
            Payment(
                id=uuid4(),
                organization_id=self.organization,
                tenant_id=lease.tenant_id,
                lease_id=lease.id,
                amount=Decimal(amount),
                currency=currency,
                method=PaymentMethod.CASH,
                received_on=charge.due_date,
                exchange_rate=rate and Decimal(rate),
                receipt_number=self.receipts,
                receipt_snapshot={},
                idempotency_key=uuid4(),
            )
        )
        self.add(
            PaymentAllocation(
                organization_id=self.organization,
                payment_id=payment.id,
                rent_charge_id=charge.id,
                amount_in_charge_currency=Decimal(paid or amount),
                amount_in_payment_currency=Decimal(amount),
                exchange_rate=None if currency is lease.currency else Decimal(rate or 0),
            )
        )

    def rate(self, value: int, day: str) -> None:
        self.add(
            ExchangeRate(
                organization_id=self.organization,
                rate=Decimal(value),
                effective_date=date.fromisoformat(day),
                set_by_user_id=self.user,
            )
        )

    def ticket(self, unit: Property, status: TicketStatus) -> None:
        done = datetime(2026, 6, 1, tzinfo=UTC)
        self.add(
            Ticket(
                organization_id=self.organization,
                property_id=unit.id,
                opened_by_user_id=self.user,
                category=TicketCategory.OTHER,
                title="Something",
                status=status,
                resolved_at=done
                if status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}
                else None,
                closed_at=done if status is TicketStatus.CLOSED else None,
            )
        )


@pytest.fixture
def books(landlord: Callable[..., Person], save: Save) -> tuple[Person, Books]:
    person = landlord()
    return person, Books(person)


def rent(summary: Any) -> dict[str, list[str]]:
    keys = ("expected", "collected", "outstanding", "overdue")
    return {row["currency"]: [row[key] for key in keys] for row in summary["rent"]}


def test_an_empty_organization(books: tuple[Person, Books]) -> None:
    person, _ = books
    summary = person.get("/dashboard/summary").json()
    nothing = ["0.00"] * 4
    assert summary == {
        "fromDate": "2026-06-01",
        "toDate": "2026-06-30",
        "exchangeRate": None,
        "occupancy": {"rented": 0, "vacant": 0, "underRenovation": 0, "rate": None},
        "rent": summary["rent"],
        "combinedUsd": {"collected": "0.00", "outstanding": "0.00", "overdue": "0.00"},
        "leases": {"endingWithin90Days": 0, "pastEnd": 0},
        "tickets": {"open": 0, "inProgress": 0},
    }
    assert rent(summary) == {"USD": nothing, "LBP": nothing}
    assert person.get("/dashboard/alerts").json() == {
        "overdue": {"total": 0, "items": []},
        "endingLeases": {"total": 0, "items": []},
    }


def test_rent_figures(books: tuple[Person, Books], save: Save) -> None:
    person, b = books
    usd, lbp = b.lease("Dollar"), b.lease("Lira", currency=Currency.LBP)
    b.charge(usd, "2026-05-01", 500)  # overdue, before the period
    june = b.charge(usd, "2026-06-01", 500)
    b.charge(usd, "2026-06-15", 200)  # due today: owed, but not overdue
    b.charge(usd, "2026-06-20", 300)  # due later this month: expected only
    b.charge(usd, "2026-06-02", 999, **VOIDED)
    b.pay(usd, june, 100)
    b.pay(usd, june, 17_900_000, rate=89_500, paid="200")  # its own rate, not today's
    june_lbp = b.charge(lbp, "2026-06-01", 45_000_000)
    b.pay(lbp, june_lbp, 9_000_000, rate=90_000)
    save(*b.rows)

    without_rate = person.get("/dashboard/summary").json()
    assert rent(without_rate) == {
        # expected 500 + 200 + 300; owed 500 + 200 + 200 today; overdue without today's 200
        "USD": ["1000.00", "300.00", "900.00", "700.00"],
        "LBP": ["45000000.00", "9000000.00", "36000000.00", "36000000.00"],
    }
    # 100 + 17,900,000 / 89,500 + 9,000,000 / 90,000
    expected = {"collected": "400.00", "outstanding": None, "overdue": None}
    assert without_rate["combinedUsd"] == expected

    rates = Books(person)
    rates.rate(89_500, "2026-06-01")
    rates.rate(100_000, "2026-06-10")
    rates.rate(50_000, "2026-06-16")  # tomorrow's
    save(*rates.rows)
    with_rate = person.get("/dashboard/summary").json()
    assert with_rate["exchangeRate"] == {"rate": "100000.0000", "effectiveDate": "2026-06-10"}
    # 36,000,000 / 100,000 = 360. The collected total did not move.
    assert with_rate["combinedUsd"] == {
        "collected": "400.00",
        "outstanding": "1260.00",
        "overdue": "1060.00",
    }

    may = person.get("/dashboard/summary", **{"from": "2026-05-01", "to": "2026-05-31"}).json()
    assert rent(may)["USD"] == ["500.00", "0.00", "900.00", "700.00"]
    only_from = person.get("/dashboard/summary", **{"from": "2026-05-10"}).json()
    assert (only_from["fromDate"], only_from["toDate"]) == ("2026-05-10", "2026-05-31")


def test_a_voided_payment_counts_nowhere(
    books: tuple[Person, Books], save: Save, as_owner: Callable[..., Any]
) -> None:
    person, b = books
    lease = b.lease("Someone")
    b.pay(lease, b.charge(lease, "2026-06-01", 500), 500)
    save(*b.rows)
    assert person.get("/dashboard/alerts").json()["overdue"]["total"] == 0
    as_owner(
        "UPDATE app.payments SET voided_at = now(), void_reason = 'x' WHERE organization_id = $1",
        b.organization,
    )
    summary = person.get("/dashboard/summary").json()
    assert rent(summary)["USD"] == ["500.00", "0.00", "500.00", "500.00"]
    assert summary["combinedUsd"]["collected"] == "0.00"


def test_occupancy_and_tickets(books: tuple[Person, Books], save: Save) -> None:
    person, b = books
    for status in (PropertyStatus.RENTED, PropertyStatus.RENTED, PropertyStatus.UNDER_RENOVATION):
        b.unit(status)
    vacant = b.unit(PropertyStatus.VACANT)
    for ticket_status in TicketStatus:
        b.ticket(vacant, ticket_status)
    save(*b.rows)
    summary = person.get("/dashboard/summary").json()
    assert summary["tickets"] == {"open": 1, "inProgress": 1}
    assert summary["occupancy"] == {
        "rented": 2,
        "vacant": 1,
        "underRenovation": 1,
        "rate": "0.67",
    }


def test_overdue_list(books: tuple[Person, Books], save: Save) -> None:
    person, b = books
    late, later, fine = b.lease("Late"), b.lease("Later"), b.lease("Fine")
    b.charge(late, "2026-04-01", 500)
    may = b.charge(late, "2026-05-01", 500)
    b.pay(late, may, 150)
    b.charge(later, "2026-06-01", 700)
    b.charge(fine, "2026-06-15", 500)
    save(*b.rows)
    overdue = person.get("/dashboard/alerts").json()["overdue"]
    assert overdue["total"] == 2
    assert [row["tenant"]["fullName"] for row in overdue["items"]] == ["Late", "Later"]
    first = overdue["items"][0]
    assert first["lease"] == {"id": str(late.id)}
    assert (first["overdueAmount"], first["currency"]) == ("850.00", "USD")
    assert (first["oldestDueDate"], first["daysOverdue"]) == ("2026-04-01", 75)


def test_ending_leases(books: tuple[Person, Books], save: Save) -> None:
    person, b = books
    b.lease("Past end", start="2025-06-15", end="2026-06-14")
    b.lease("Protection over", start="2022-06-15", end="2025-06-14")
    b.lease("Ends today", start="2025-06-16", end="2026-06-15")
    b.lease("In 90 days", start="2023-09-14", end="2026-09-13")
    b.lease("In 91 days", end="2026-09-14")
    b.lease("Closed", start="2025-06-15", end="2026-06-14", status=LeaseStatus.ENDED)
    renewed = b.lease("Renewed", start="2025-07-01", end="2026-06-30")
    b.lease("Renewed", start="2026-07-01", end="2027-06-30", renews=renewed)
    undecided = b.lease("Draft renewal", start="2025-07-01", end="2026-06-30")
    draft = {"status": LeaseStatus.DRAFT, "renews": undecided}
    b.lease("Draft renewal", start="2026-07-01", end="2027-06-30", **draft)  # type: ignore[arg-type]
    save(*b.rows)

    assert person.get("/dashboard/summary").json()["leases"] == {
        "endingWithin90Days": 3,
        "pastEnd": 2,
    }
    ending = person.get("/dashboard/alerts").json()["endingLeases"]
    assert ending["total"] == 5
    seen = [(r["tenant"]["fullName"], r["isPastEnd"], r["isProtected"]) for r in ending["items"]]
    assert seen == [
        ("Protection over", True, False),
        ("Past end", True, True),
        ("Ends today", False, True),
        ("Draft renewal", False, True),
        ("In 90 days", False, False),  # its three years end on the agreed day
    ]


def test_income_by_month(books: tuple[Person, Books], save: Save) -> None:
    person, b = books
    lease = b.lease("Someone")
    january = b.charge(lease, "2026-01-31", 500)
    b.charge(lease, "2026-03-01", 500)
    b.pay(lease, january, 200)
    save(*b.rows)

    def income(**params: str) -> Any:
        return person.get("/dashboard/income-by-month", **params).json()

    months = income(currency="USD", **{"from": "2026-01", "to": "2026-03"})["months"]
    assert months == [
        {"month": "2026-01", "expected": "500.00", "collected": "200.00"},
        {"month": "2026-02", "expected": "0.00", "collected": "0.00"},
        {"month": "2026-03", "expected": "500.00", "collected": "0.00"},
    ]
    default = income(currency="LBP")["months"]
    assert [default[0]["month"], default[-1]["month"], len(default)] == ["2025-07", "2026-06", 12]
    assert {row["expected"] for row in default} == {"0.00"}


@pytest.mark.parametrize(
    ("path", "params", "code"),
    [
        ("summary", {"from": "2026-06-02", "to": "2026-06-01"}, "BEFORE_FROM"),
        ("income-by-month", {"currency": "USD", "from": "2026-02", "to": "2026-01"}, "BEFORE_FROM"),
        (
            "income-by-month",
            {"currency": "USD", "from": "2024-01", "to": "2026-01"},
            "MORE_THAN_24_MONTHS",
        ),
        ("income-by-month", {"currency": "EUR"}, "ENUM"),
        ("income-by-month", {"currency": "USD", "from": "2026-13"}, "STRING_PATTERN_MISMATCH"),
    ],
)
def test_refused_periods(
    books: tuple[Person, Books], path: str, params: dict[str, str], code: str
) -> None:
    response = books[0].get(f"/dashboard/{path}", **params)
    assert response.status_code == 422
    assert response.json()["details"]["fields"][0]["code"] == code


def test_another_organization_changes_nothing(
    books: tuple[Person, Books], landlord: Callable[..., Person], save: Save
) -> None:
    person, b = books
    lease = b.lease("Private", end="2026-06-30")
    b.charge(lease, "2026-05-01", 500)
    b.ticket(b.unit(), TicketStatus.OPEN)
    b.rate(89_500, "2026-06-01")
    save(*b.rows)
    assert person.get("/dashboard/alerts").json()["overdue"]["total"] == 1

    neighbour = landlord("Neighbour")
    summary = neighbour.get("/dashboard/summary").json()
    assert rent(summary)["USD"] == ["0.00"] * 4
    assert summary["exchangeRate"] is None
    assert summary["occupancy"]["rate"] is None
    assert summary["tickets"] == {"open": 0, "inProgress": 0}
    assert "Private" not in neighbour.get("/dashboard/alerts").text
