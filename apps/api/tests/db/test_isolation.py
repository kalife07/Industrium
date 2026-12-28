"""Row-level security: the second barrier between organizations, and around the tenant portal."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.core.clock import today
from app.models import Base
from tests.db.conftest import AsWorld, Test
from tests.db.connection import Connection
from tests.db.world import CUSTOM_RENT, LEASE, PAYMENT, RENT_CHANGE, World

# Every table that belongs to an organization, so a new one can't be forgotten.
OWNED = [
    table.name
    for table in Base.metadata.sorted_tables
    if "organization_id" in table.columns and table.name != "audit_logs"
]

INVITE = """
INSERT INTO app.tenant_invitations (organization_id, tenant_id, token_hash, expires_at)
VALUES ($1, $2, $3, now() + $4::interval)
"""


async def fill(w: World) -> UUID:
    """At least one row of organization A in every table, so "sees nothing" means something."""
    db, a, me = w.db, w.a, w.landlord_a
    draft, first, last = uuid4(), date(2026, 1, 1), date(2026, 12, 31)
    await db.run(LEASE, *w.lease(draft, first, last, place=w.chalet, status="DRAFT"))
    await db.run(CUSTOM_RENT, a, draft, first, last)
    await db.run(RENT_CHANGE, a, w.lease_id, 1, last, last)
    payment, ticket, bill = await w.pay(500), uuid4(), uuid4()
    await db.run(
        "INSERT INTO app.payment_allocations (organization_id, payment_id, rent_charge_id,"
        " amount_in_charge_currency, amount_in_payment_currency) VALUES ($1, $2, $3, 500, 500)",
        *(a, payment, w.charges[0]),
    )
    await db.run(
        "INSERT INTO app.expenses (organization_id, building, category, borne_by, amount,"
        " currency, incurred_on) VALUES ($1, 'Cedar', 'WATER', 'LANDLORD', 5, 'USD', '2026-01-01')",
        a,
    )
    await db.run(
        "INSERT INTO app.exchange_rates (organization_id, rate, effective_date, set_by_user_id)"
        " VALUES ($1, 89500, '2026-01-01', $2)",
        *(a, me),
    )
    await db.run(
        "INSERT INTO app.tickets (id, organization_id, property_id, opened_by_user_id, category,"
        " title) VALUES ($1, $2, $3, $4, 'OTHER', 'Private to the landlord')",
        *(ticket, a, w.flat, me),
    )
    await db.run(
        "INSERT INTO app.ticket_comments (organization_id, ticket_id, author_user_id, author_role,"
        " body) VALUES ($1, $2, $3, 'LANDLORD', 'Note')",
        *(a, ticket, me),
    )
    document = (
        "INSERT INTO app.documents (id, organization_id, type, {0}, storage_path, file_name,"
        " uploaded_by_user_id) VALUES ($1, $2, $3, $4, gen_random_uuid()::text, 'x', $5)"
    )
    await db.run(document.format("tenant_id"), uuid4(), a, "ID_CARD", w.tenant, me)
    await db.run(document.format("payment_id"), uuid4(), a, "RECEIPT", payment, me)
    await db.run(document.format("property_id"), bill, a, "OTHER", w.flat, me)
    await db.run(
        "INSERT INTO app.document_readings (organization_id, document_id, kind, model,"
        " prompt_version, requested_by_user_id) VALUES ($1, $2, 'EXPENSE_BILL', 'm', 'v1', $3)",
        *(a, bill, me),
    )
    await db.run(INVITE, a, w.tenant, f"good-{w.tenant}", timedelta(days=7))
    await db.run(INVITE, a, w.other_tenant, f"late-{w.tenant}", timedelta(days=-1))
    return payment


async def visible(db: Connection, organization: UUID) -> dict[str, int]:
    counts = {}
    for table in OWNED:
        sql = f"SELECT count(*) FROM app.{table} WHERE organization_id = $1"  # noqa: S608
        counts[table] = await db.value(sql, organization)
    return {table: count for table, count in counts.items() if count}


def test_one_organization_sees_and_changes_nothing_of_another(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        await fill(w)
        assert set(await visible(w.db, w.a)) == set(OWNED)

        await w.as_b()
        assert await visible(w.db, w.a) == {}
        assert await w.db.value("SELECT count(*) FROM app.organizations") == 1
        rename = "UPDATE app.tenants SET full_name = 'x' WHERE id = $1"
        assert await w.db.run(rename, w.tenant) == 0
        assert await w.db.run("DELETE FROM app.tenants WHERE id = $1", w.tenant) == 0
        insert = (
            "INSERT INTO app.properties (organization_id, type, caza, city)"
            " VALUES ($1, 'OFFICE', 'BEIRUT', 'x')"
        )
        await w.db.refused("row-level security", insert, w.a)
        move = "UPDATE app.properties SET organization_id = $1"
        await w.db.refused("row-level security", move, w.a)
        await w.db.refused("row-level security", PAYMENT, *w.payment(uuid4(), 99, 10, "USD", None))

    world(rule)


def test_nobody_sees_nothing(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        await fill(w)
        await w.db.become(None)
        assert await visible(w.db, w.a) == {}
        assert await w.db.value("SELECT count(*) FROM app.organizations") == 0

    world(rule)


def test_a_renter_sees_only_their_own_records(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        db = w.db
        await fill(w)
        accept = "SELECT app.accept_invitation($1, 'renter@example.test', 'ar')"
        await db.become(w.renter)
        for token in ("made-up", f"late-{w.tenant}"):
            await db.refused("INVITATION_INVALID", accept, token)
        assert await db.value(accept, f"good-{w.tenant}") == w.tenant
        await db.refused("INVITATION_INVALID", accept, f"good-{w.tenant}")

        await db.become(w.renter, role="TENANT")
        assert await visible(db, w.a) == {
            "properties": 1,
            "tenants": 1,
            "leases": 1,
            "lease_rent_changes": 1,
            "rent_charges": 12,
            "payments": 1,
            "payment_allocations": 1,
            "documents": 1,
        }
        assert await db.value("SELECT type FROM app.documents") == "RECEIPT"

        ticket = uuid4()
        await db.run(
            "INSERT INTO app.tickets (id, organization_id, property_id, lease_id, tenant_id,"
            " opened_by_user_id, category, title)"
            " VALUES ($1, $2, $3, $4, $5, $6, 'PLUMBING', 'Leak')",
            *(ticket, w.a, w.flat, w.lease_id, w.tenant, w.renter),
        )
        comment = (
            "INSERT INTO app.ticket_comments (organization_id, ticket_id, author_user_id,"
            " author_role, body) VALUES ($1, $2, $3, $4, 'Hello')"
        )
        await db.run(comment, w.a, ticket, w.renter, "TENANT")
        await db.refused("row-level security", comment, w.a, ticket, w.renter, "LANDLORD")
        assert await db.run("UPDATE app.tickets SET status = 'IN_PROGRESS'") == 0
        assert await db.run("UPDATE app.tenants SET full_name = 'x'") == 0
        assert await db.run("DELETE FROM app.tenants") == 0
        await db.refused("row-level security", PAYMENT, *w.payment(uuid4(), 9, 10, "USD", None))

    world(rule)


def test_platform_staff_see_no_business_data(
    world: AsWorld, login: Callable[[], UUID], as_owner: Callable[..., Any]
) -> None:
    staff = login()
    as_owner(
        "INSERT INTO app.users (id, role, full_name, email)"
        " VALUES ($1, 'ADMIN', 'Staff', 'staff@example.test')",
        staff,
    )

    async def rule(w: World) -> None:
        await fill(w)
        suspend = "SELECT app.set_organization_status($1, 'SUSPENDED')"
        await w.db.refused("ADMIN_ONLY", suspend, w.b)
        await w.db.become(w.landlord_a, role="ADMIN")  # claiming the role isn't enough
        await w.db.refused("ADMIN_ONLY", suspend, w.b)

        await w.db.become(staff, role="ADMIN")
        assert await visible(w.db, w.a) == {}
        assert await w.db.value("SELECT count(*) FROM app.organizations WHERE id = $1", w.a) == 1
        await w.db.value(suspend, w.b)
        status = "SELECT status FROM app.organizations WHERE id = $1"
        assert await w.db.value(status, w.b) == "SUSPENDED"

    world(rule)


def test_a_login_can_create_only_one_organization(
    as_api: Callable[[Test], None], login: Callable[[], UUID]
) -> None:
    async def test(db: Connection) -> None:
        create = "SELECT app.create_organization('X', 'Y', 'y@example.test', NULL, 'ar')"
        await db.become(user)
        await db.refused("permission denied", "INSERT INTO app.organizations (name) VALUES ('x')")
        await db.run(create)
        await db.refused("ACCOUNT_ALREADY_EXISTS", create)

    user = login()
    as_api(test)


def test_beirut_agrees_with_the_database(as_api: Callable[[Test], None]) -> None:
    async def test(db: Connection) -> None:
        sql = "SELECT (now() AT TIME ZONE 'Asia/Beirut')::date"
        assert await db.value(sql) == today()

    as_api(test)
