"""Demo data for local development. Everyone here is fictional, and dates follow today's date.

Running it again replaces the demo organization and leaves everything else alone.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx2
from pydantic import HttpUrl
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.clock import today
from app.core.config import MigrationSettings
from app.core.storage import get_storage
from app.models import (
    Base,
    Document,
    ExchangeRate,
    Expense,
    Lease,
    LeaseCustomRent,
    Organization,
    Payment,
    PaymentAllocation,
    Property,
    RentCharge,
    Tenant,
    Ticket,
    User,
)
from app.models.enums import (
    Caza,
    CostBearer,
    Currency,
    ExpenseCategory,
    IdDocumentType,
    LeaseStatus,
    Locale,
    PaymentFrequency,
    PaymentMethod,
    PropertyStatus,
    PropertyType,
    Role,
    TicketCategory,
    TicketStatus,
)
from app.modules.leases.schedule import ONE_DAY, add_months, periods, protected_end_date
from app.modules.payments import receipts
from app.money.conversion import usd_to_lbp
from app.pdf.templates.receipt_v1 import PaidPeriod
from app.scripts.rows import add_in_order
from app.scripts.throwaway import refuse_unless_local

EMAIL = "demo@example.com"
PASSWORD = "demo-only-password"  # noqa: S105
DEMO_RATE = Decimal(89_500)
# More about some tenants. The numbers are made up.
PROFILES: dict[str, dict[str, object]] = {
    "Karim Haddad": {
        "full_name_ar": "كريم حداد",
        "email": "karim@example.com",
        "nationality": "LB",
        "id_document_type": IdDocumentType.ID_CARD,
        "id_document_number": "000000001234",
        "emergency_contact_name": "Salma Haddad",
        "emergency_contact_phone": "+96170000301",
    },
    "Maya Khoury": {
        "full_name_ar": "مايا خوري",
        "nationality": "LB",
        "id_document_type": IdDocumentType.PASSPORT,
        "id_document_number": "XX0000002",
    },
    "Rami Example": {"full_name_ar": "رامي مثال"},
    "Ziad Example": {"archived_at": datetime.now(UTC)},
    "Lea Saad": {"full_name_ar": "ليا سعد", "email": "lea@example.com", "nationality": "FR"},
}


class SeedSettings(MigrationSettings):
    supabase_url: HttpUrl
    supabase_publishable_key: str


@dataclass(frozen=True)
class Receipt:
    payment: Payment
    unit: Property
    tenant: Tenant
    paid: PaidPeriod
    credit: Decimal


class Demo:
    """Collects the rows of one organization."""

    def __init__(self, user: UUID, now: date, email: str = EMAIL) -> None:
        self.today = now
        self.month = now.replace(day=1)
        self.organization = uuid4()
        self.user = user
        self.receipts: list[Receipt] = []
        self.parties: dict[UUID, tuple[Property, Tenant]] = {}
        self.agency = Organization(
            id=self.organization,
            name="Cedar Rentals",
            name_ar="الأرز للإيجارات",
            phone="+96170000100",
            address="Dbayeh, Metn",
        )
        self.rows: list[Base] = [
            self.agency,
            User(
                id=user,
                organization_id=self.organization,
                role=Role.LANDLORD,
                full_name="Rana Example",
                email=email,
                phone="+96170000100",
                locale=Locale.AR,
            ),
        ]

    def unit(
        self, reference: str, type: PropertyType, caza: Caza, city: str, **more: object
    ) -> Property:
        unit = Property(
            id=uuid4(),
            organization_id=self.organization,
            reference=reference,
            type=type,
            caza=caza,
            city=city,
            **more,
        )
        self.rows.append(unit)
        return unit

    def tenant(self, name: str, phone: str) -> Tenant:
        renter = Tenant(
            id=uuid4(),
            organization_id=self.organization,
            full_name=name,
            phone=phone,
            **PROFILES.get(name, {}),
        )
        self.rows.append(renter)
        return renter

    def lease(
        self,
        unit: Property,
        tenant: str,
        phone: str,
        rent: int,
        start: date,
        months: int,
        *,
        currency: Currency = Currency.USD,
        frequency: PaymentFrequency = PaymentFrequency.MONTHLY,
        is_seasonal: bool = False,
    ) -> tuple[Lease, list[RentCharge]]:
        """An active lease with all its charges."""
        renter = self.tenant(tenant, phone)
        lease = Lease(
            id=uuid4(),
            organization_id=self.organization,
            property_id=unit.id,
            tenant_id=renter.id,
            status=LeaseStatus.ACTIVE,
            signed_on=start - timedelta(days=10),
            start_date=start,
            end_date=add_months(start, months) - ONE_DAY,
            protected_end_date=None if is_seasonal else protected_end_date(start),
            is_seasonal=is_seasonal,
            rent_amount=Decimal(rent),
            currency=currency,
            payment_frequency=frequency,
        )
        self.parties[lease.id] = unit, renter
        unit.status = PropertyStatus.RENTED
        charges = [
            RentCharge(
                id=uuid4(),
                organization_id=self.organization,
                lease_id=lease.id,
                sequence=period.sequence,
                period_start=period.start,
                period_end=period.end,
                due_date=period.start,
                amount=lease.rent_amount,
                currency=currency,
            )
            for period in periods(lease.start_date, lease.end_date, frequency)
        ]
        self.rows += [lease, *charges]
        return lease, charges

    def pay(
        self,
        lease: Lease,
        charge: RentCharge,
        amount: Decimal | None = None,
        *,
        lbp: bool = False,
        extra: int = 0,
        cancelled: str | None = None,
    ) -> None:
        """Pays a charge, or part of it, a few days after it was due. `lbp` pays USD rent in LBP,
        and `extra` is paid in advance."""
        covered = amount or charge.amount
        paid = usd_to_lbp(covered, DEMO_RATE) if lbp else covered
        currency = Currency.LBP if lbp else charge.currency
        payment = Payment(
            id=uuid4(),
            organization_id=self.organization,
            tenant_id=lease.tenant_id,
            lease_id=lease.id,
            amount=paid + extra,
            currency=currency,
            method=PaymentMethod.CASH,
            received_on=min(charge.due_date + timedelta(days=3), self.today),
            exchange_rate=DEMO_RATE if currency is Currency.LBP else None,
            idempotency_key=uuid4(),
            voided_at=datetime.now(UTC) if cancelled else None,
            void_reason=cancelled,
        )
        period = PaidPeriod(
            period_start=charge.period_start,
            period_end=charge.period_end,
            currency=charge.currency,
            amount=covered,
            amount_paid=paid,
            still_owed=charge.amount - covered,
        )
        self.receipts.append(Receipt(payment, *self.parties[lease.id], period, Decimal(extra)))
        self.rows.append(payment)
        if cancelled:  # its share would be refused, because the charge is paid by another one
            return
        self.rows.append(
            PaymentAllocation(
                organization_id=self.organization,
                payment_id=payment.id,
                rent_charge_id=charge.id,
                amount_in_charge_currency=covered,
                amount_in_payment_currency=paid,
                exchange_rate=DEMO_RATE if currency is not charge.currency else None,
            )
        )

    def number_receipts(self) -> None:
        """By date, as if they had been recorded one after the other."""
        self.receipts.sort(key=lambda receipt: receipt.payment.received_on)
        for number, one in enumerate(self.receipts, start=1):
            one.payment.receipt_number = number
            printed = receipts.compose(
                one.payment, self.agency, one.unit, one.tenant, [one.paid], one.credit, Locale.AR
            )
            one.payment.receipt_snapshot = {"receipt": printed.model_dump(mode="json")}
        self.agency.next_receipt_number = len(self.receipts) + 1

    def due(self, charges: list[RentCharge]) -> list[RentCharge]:
        return [charge for charge in charges if charge.due_date <= self.today]

    def ticket(
        self, unit: Property, category: TicketCategory, title: str, status: TicketStatus
    ) -> None:
        self.rows.append(
            Ticket(
                organization_id=self.organization,
                property_id=unit.id,
                opened_by_user_id=self.user,
                category=category,
                title=title,
                status=status,
                resolved_at=datetime.now(UTC) if status is TicketStatus.RESOLVED else None,
            )
        )

    def build(self) -> list[Base]:
        flat, shop = PropertyType.APARTMENT, PropertyType.RETAIL
        cedar = {"building": "Cedar"}
        a1 = self.unit("A1", flat, Caza.METN, "Dbayeh", floor="1", area_m2=Decimal(140), **cedar)
        a2 = self.unit("A2", flat, Caza.METN, "Dbayeh", floor="2", area_m2=Decimal(140), **cedar)
        a3 = self.unit("A3", flat, Caza.METN, "Dbayeh", floor="3", area_m2=Decimal(160), **cedar)
        office = self.unit("B1", PropertyType.OFFICE, Caza.BEIRUT, "Beirut", building="Hamra 12")
        store = self.unit("C1", shop, Caza.TRIPOLI, "Tripoli")
        chalet = self.unit("D1", PropertyType.CHALET, Caza.KESERWAN, "Faraya")
        house = self.unit("E1", flat, Caza.SIDON, "Sidon", floor="4")
        works = self.unit("F1", flat, Caza.ZAHLE, "Zahle")
        works.status = PropertyStatus.UNDER_RENOVATION

        # One building with every kind of unit. Its owner isn't the agency.
        marina = {
            "building": "Marina Tower",
            "neighborhood": "Kaslik",
            "owner_name": "Samir Example",
            "owner_name_ar": "سمير مثال",
            "owner_phone": "+96170000200",
        }
        caza, city = Caza.KESERWAN, "Jounieh"
        cafe = self.unit("M1", shop, caza, city, floor="GF", area_m2=Decimal(95), **marina)
        free = self.unit(
            "M2", PropertyType.OFFICE, caza, city, floor="1", area_m2=Decimal(80), **marina
        )
        home = self.unit("M3", flat, caza, city, floor="2", area_m2=Decimal(180), **marina)
        painted = self.unit("M4", flat, caza, city, floor="3", area_m2=Decimal(180), **marina)
        painted.status = PropertyStatus.UNDER_RENOVATION

        # Past its agreed end, but the tenant is still protected. Pays partly in LBP.
        lease, charges = self.lease(
            a1, "Karim Haddad", "+96170000001", 650, add_months(self.month, -13), 12
        )
        for charge in self.due(charges):
            self.pay(lease, charge, lbp=charge.sequence % 4 == 0)

        # Ends soon, and owes the last two months and a part of the one before.
        lease, charges = self.lease(
            a2, "Maya Khoury", "+96170000002", 500, add_months(self.month, -10), 12
        )
        *paid, partly, _, _ = self.due(charges)
        for charge in paid:
            self.pay(lease, charge)
        self.pay(lease, partly, Decimal(200))
        self.pay(lease, partly, Decimal(200), cancelled="Entered twice")

        quarterly = {"frequency": PaymentFrequency.QUARTERLY}
        lease, charges = self.lease(
            office,
            *("Nour Studio", "+96170000003", 2400, add_months(self.month, -6), 36),
            **quarterly,  # type: ignore[arg-type]
        )
        for charge in self.due(charges):
            self.pay(lease, charge)

        lease, charges = self.lease(
            store,
            *("Omar Trading", "+96170000004", 45_000_000, add_months(self.month, -8), 36),
            currency=Currency.LBP,
        )
        for charge in self.due(charges)[:-1]:
            self.pay(lease, charge)

        lease, charges = self.lease(
            chalet,
            *("Lea Saad", "+96170000005", 900, add_months(self.month, -1), 4),
            is_seasonal=True,
        )
        for charge in self.due(charges):
            self.pay(lease, charge)

        lease, charges = self.lease(
            house,
            *("Hassan Nasser", "+96170000006", 7200, add_months(self.month, -4), 36),
            frequency=PaymentFrequency.ANNUAL,
        )
        self.pay(lease, charges[0])

        for unit, name, phone, rent, months_ago in (
            (cafe, "Cafe Zeytoun", "+96170000007", 1200, 7),
            (home, "Tala Mansour", "+96170000008", 850, 3),
        ):
            lease, charges = self.lease(
                unit, name, phone, rent, add_months(self.month, -months_ago), 36
            )
            for charge in self.due(charges):
                # The home's tenant paid a little more the last time.
                is_last = unit is home and charge is self.due(charges)[-1]
                self.pay(lease, charge, extra=150 if is_last else 0)

        # Moved out over a year ago, so archived. The leases and receipts are kept.
        lease, charges = self.lease(
            a3, "Ziad Example", "+96170000009", 600, add_months(self.month, -28), 12
        )
        for charge in charges:
            self.pay(lease, charge)
        lease.status = LeaseStatus.ENDED
        a3.status = PropertyStatus.VACANT

        # Not signed yet: a draft to preview, print and activate.
        future, unsigned = add_months(self.month, 1), uuid4()
        self.rows += [
            Lease(
                id=unsigned,
                organization_id=self.organization,
                property_id=free.id,
                tenant_id=self.tenant("Rami Example", "+96170000011").id,
                start_date=future,
                end_date=add_months(future, 12) - ONE_DAY,
                protected_end_date=protected_end_date(future),
                rent_amount=Decimal(700),
                currency=Currency.USD,
                payment_frequency=PaymentFrequency.QUARTERLY,
            ),
            LeaseCustomRent(
                organization_id=self.organization,
                lease_id=unsigned,
                start_date=add_months(future, 6),
                end_date=add_months(future, 9) - ONE_DAY,
                amount=Decimal(900),
            ),
        ]

        # No lease yet, so can still be deleted.
        self.tenant("Nadine Example", "+96170000010")

        self.ticket(a1, TicketCategory.PLUMBING, "Kitchen sink leaks", TicketStatus.OPEN)
        self.ticket(a2, TicketCategory.ELEVATOR, "Elevator stops at floor 2", TicketStatus.OPEN)
        self.ticket(office, TicketCategory.ELECTRICAL, "No light", TicketStatus.IN_PROGRESS)
        self.ticket(store, TicketCategory.GENERATOR, "Generator noise", TicketStatus.RESOLVED)

        self.rows += [
            ExchangeRate(
                organization_id=self.organization,
                rate=DEMO_RATE,
                effective_date=self.today - timedelta(days=5),
                set_by_user_id=self.user,
            ),
            Expense(
                organization_id=self.organization,
                building="Cedar",
                category=ExpenseCategory.GENERATOR,
                borne_by=CostBearer.TENANT,
                amount=Decimal(320),
                currency=Currency.USD,
                incurred_on=self.month,
            ),
            Expense(
                organization_id=self.organization,
                property_id=house.id,
                category=ExpenseCategory.REPAIR,
                borne_by=CostBearer.LANDLORD,
                amount=Decimal(4_500_000),
                currency=Currency.LBP,
                exchange_rate=DEMO_RATE,
                incurred_on=self.month,
            ),
        ]
        self.number_receipts()
        return self.rows


async def demo_login(connection: AsyncConnection, settings: SeedSettings) -> UUID:
    """The same sign-up as in the app, but the email counts as confirmed."""
    find = text("SELECT id FROM auth.users WHERE email = :email")
    user = await connection.scalar(find, {"email": EMAIL})
    if user is None:
        async with httpx2.AsyncClient() as http:
            response = await http.post(
                f"{str(settings.supabase_url).rstrip('/')}/auth/v1/signup",
                headers={"apikey": settings.supabase_publishable_key},
                json={"email": EMAIL, "password": PASSWORD},
            )
        response.raise_for_status()
        user = UUID(response.json()["id"])
        await connection.execute(
            text("UPDATE auth.users SET email_confirmed_at = now() WHERE id = :id"), {"id": user}
        )
    return UUID(str(user))


async def remove_demo(connection: AsyncConnection, user: UUID) -> list[str]:
    """Only the organization of the demo login. Returns the paths of its files."""
    organization = await connection.scalar(
        text("SELECT organization_id FROM app.users WHERE id = :id"), {"id": user}
    )
    if organization is None:
        return []
    files = await connection.scalars(
        select(Document.storage_path).where(Document.organization_id == organization)
    )
    paths = list(files)
    for table in reversed(Base.metadata.sorted_tables):
        if "organization_id" in table.columns:
            await connection.execute(table.delete().where(table.c.organization_id == organization))
    organizations = Organization.__table__
    await connection.execute(
        organizations.delete().where(organizations.c.id == organization)  # type: ignore[attr-defined]
    )
    return paths


async def fill_own_account(url: str, email: str) -> None:
    """For the test version online, where a login with a known password would let anyone in.
    It only fills an account that has nothing yet, and never removes anything."""
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as connection:
        user = await connection.scalar(
            text("SELECT id FROM auth.users WHERE email = :email AND email_confirmed_at NOTNULL"),
            {"email": email},
        )
        if user is None:
            raise SystemExit("No confirmed account has this email. Sign up in the app first.")
        known = text("SELECT count(*) FROM app.users WHERE id = :id")
        if await connection.scalar(known, {"id": user}):
            raise SystemExit("This account already has an agency. Sign up with another email.")
        async with AsyncSession(connection) as session:
            await add_in_order(session, Demo(UUID(str(user)), today(), email).build())
            await session.commit()
    await engine.dispose()


async def main() -> None:
    settings = SeedSettings()
    refuse_unless_local(settings.migration_database_url)
    engine = create_async_engine(str(settings.migration_database_url), poolclass=NullPool)
    async with engine.begin() as connection:
        user = await demo_login(connection, settings)
        old_files = await remove_demo(connection, user)
        async with AsyncSession(connection) as session:
            await add_in_order(session, Demo(user, today()).build())
            await session.commit()
    await engine.dispose()
    await get_storage().remove(old_files)
    await get_storage().close()
    print(f"Demo login: {EMAIL} / {PASSWORD}")


if __name__ == "__main__":
    asyncio.run(main())
