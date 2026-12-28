"""Two organizations. A has a rented flat, a chalet, two renters and twelve months of rent."""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from app.models.enums import PaymentFrequency
from app.modules.leases.schedule import periods, protected_end_date
from tests.db.connection import Connection

LEASE = """
INSERT INTO app.leases (id, organization_id, property_id, tenant_id, previous_lease_id, status,
  signed_on, start_date, end_date, protected_end_date, rent_amount, currency, payment_frequency)
VALUES ($1, $2, $3, $4, $5, $6, $7, $7, $8, $9, 500, 'USD', 'MONTHLY')
"""

CUSTOM_RENT = """
INSERT INTO app.lease_custom_rents (organization_id, lease_id, start_date, end_date, amount)
VALUES ($1, $2, $3, $4, 800)
"""

RENT_CHANGE = """
INSERT INTO app.lease_rent_changes
  (organization_id, lease_id, sequence, start_date, end_date, amount, agreed_on)
VALUES ($1, $2, $3, $4, $5, 600, '2026-01-01')
"""


class World:
    def __init__(self, db: Connection, landlord_a: UUID, landlord_b: UUID, renter: UUID) -> None:
        self.db = db
        self.landlord_a, self.landlord_b, self.renter = landlord_a, landlord_b, renter
        self.a: UUID
        self.b: UUID
        self.flat, self.chalet, self.office = uuid4(), uuid4(), uuid4()
        self.tenant, self.other_tenant, self.tenant_of_b = uuid4(), uuid4(), uuid4()
        self.lease_id = uuid4()
        self.charges = [uuid4() for _ in range(12)]
        self.receipts = 0

    async def as_a(self) -> None:
        await self.db.become(self.landlord_a, self.a, "LANDLORD")

    async def as_b(self) -> None:
        await self.db.become(self.landlord_b, self.b, "LANDLORD")

    async def build(self) -> None:
        db = self.db
        create = "SELECT app.create_organization($1, 'Someone', 'someone@example.test', NULL, 'ar')"
        await db.become(self.landlord_a)
        self.a = await db.value(create, "Org A")
        await db.become(self.landlord_b)
        self.b = await db.value(create, "Org B")

        place = "INSERT INTO app.properties (id, organization_id, type, caza, city) VALUES "
        person = "INSERT INTO app.tenants (id, organization_id, full_name, phone) VALUES "
        await self.as_b()
        await db.run(place + "($1, $2, 'OFFICE', 'BEIRUT', 'Beirut')", self.office, self.b)
        await db.run(person + "($1, $2, 'Of B', '+96170000009')", self.tenant_of_b, self.b)
        await self.as_a()
        await db.run(place + "($1, $2, 'APARTMENT', 'METN', 'Dbayeh')", self.flat, self.a)
        await db.run(place + "($1, $2, 'CHALET', 'KESERWAN', 'Faraya')", self.chalet, self.a)
        await db.run(person + "($1, $2, 'One', '+96170000002')", self.tenant, self.a)
        await db.run(person + "($1, $2, 'Two', '+96170000003')", self.other_tenant, self.a)

        first, last = date(2026, 1, 1), date(2026, 12, 31)
        await db.run(LEASE, *self.lease(self.lease_id, first, last))
        schedule = periods(first, last, PaymentFrequency.MONTHLY)
        for charge, period in zip(self.charges, schedule, strict=True):
            await db.run(
                "INSERT INTO app.rent_charges (id, organization_id, lease_id, sequence,"
                " period_start, period_end, due_date, amount, currency)"
                " VALUES ($1, $2, $3, $4, $5, $6, $5, 500, 'USD')",
                charge,
                self.a,
                self.lease_id,
                period.sequence,
                period.start,
                period.end,
            )

    def lease(
        self,
        id: UUID,
        start: date,
        end: date,
        status: str = "ACTIVE",
        place: UUID | None = None,
        tenant: UUID | None = None,
        renews: UUID | None = None,
    ) -> tuple[object, ...]:
        """Values for LEASE."""
        return (
            id,
            self.a,
            place or self.flat,
            tenant or self.tenant,
            renews,
            status,
            start,
            end,
            protected_end_date(start),
        )

    async def pay(self, amount: int, currency: str = "USD", rate: int | None = None) -> UUID:
        payment = uuid4()
        self.receipts += 1
        await self.db.run(PAYMENT, *self.payment(payment, self.receipts, amount, currency, rate))
        return payment

    def payment(
        self, id: UUID, receipt: int, amount: int, currency: str, rate: int | None
    ) -> tuple[object, ...]:
        """Values for PAYMENT."""
        saved_rate = None if rate is None else Decimal(rate)
        return (
            id,
            self.a,
            self.tenant,
            self.lease_id,
            Decimal(amount),
            currency,
            saved_rate,
            receipt,
        )


PAYMENT = """
INSERT INTO app.payments (id, organization_id, tenant_id, lease_id, amount, currency, method,
  received_on, exchange_rate, receipt_number, receipt_snapshot, idempotency_key)
VALUES ($1, $2, $3, $4, $5, $6, 'CASH', '2026-01-05', $7, $8, '{}', gen_random_uuid())
"""

ALLOCATION = """
INSERT INTO app.payment_allocations (organization_id, payment_id, rent_charge_id,
  amount_in_charge_currency, amount_in_payment_currency, exchange_rate)
VALUES ($1, $2, $3, $4::numeric, $5::numeric, $6::numeric)
"""
