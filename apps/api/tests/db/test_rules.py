"""The rules the database enforces by itself, whatever the API does."""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from tests.db.conftest import AsWorld
from tests.db.world import ALLOCATION, CUSTOM_RENT, LEASE, PAYMENT, RENT_CHANGE, World

Y2026 = (date(2026, 1, 1), date(2026, 12, 31))
Y2027 = (date(2027, 1, 1), date(2027, 12, 31))


def test_lease_overlaps(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        overlapping = (date(2026, 12, 31), date(2027, 12, 30))
        await w.db.refused("leases_no_overlap", LEASE, *w.lease(uuid4(), *overlapping))
        draft = uuid4()
        await w.db.run(LEASE, *w.lease(draft, *overlapping, status="DRAFT"))
        activate = "UPDATE app.leases SET status = 'ACTIVE' WHERE id = $1"
        await w.db.refused("leases_no_overlap", activate, draft)
        await w.db.run(LEASE, *w.lease(uuid4(), *Y2027))  # the day after is fine

    world(rule)


def test_renewals(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        stranger = w.lease(uuid4(), *Y2027, tenant=w.other_tenant, renews=w.lease_id)
        await w.db.refused("fkey", LEASE, *stranger)
        await w.db.run(LEASE, *w.lease(uuid4(), *Y2027, renews=w.lease_id))
        again = w.lease(uuid4(), date(2028, 1, 1), date(2028, 12, 31), renews=w.lease_id)
        await w.db.refused("leases_one_renewal", LEASE, *again)

    world(rule)


def test_lease_fields(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        old = w.lease(uuid4(), date(1990, 1, 1), date(1990, 12, 31))
        await w.db.refused("leases_not_old_rent", LEASE, *old)
        elsewhere = w.lease(uuid4(), *Y2026, place=w.office)
        await w.db.refused("fkey", LEASE, *elsewhere)

        draft = uuid4()
        await w.db.run(LEASE, *w.lease(draft, *Y2026, place=w.chalet, status="DRAFT"))
        for constraint, change in {
            "leases_protection_unless_seasonal": "is_seasonal = true",
            "leases_signed_before_active": "status = 'ACTIVE', signed_on = NULL",
            "leases_termination_date": "status = 'TERMINATED'",
            "leases_lbp_whole": "currency = 'LBP', rent_amount = 10.5",
            "leases_contract_languages": "language_pair = 'AR_FR'",
            "leases_prevailing_in_pair": "template_version = 'v1', language_pair = 'AR_FR',"
            " prevailing_language = 'en'",
        }.items():
            sql = f"UPDATE app.leases SET {change} WHERE id = $1"  # noqa: S608
            await w.db.refused(constraint, sql, draft)
        seasonal = "UPDATE app.leases SET is_seasonal = true, protected_end_date = NULL"
        await w.db.run(seasonal + " WHERE id = $1", draft)

    world(rule)


def test_custom_rents(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        draft, june, july = uuid4(), date(2026, 6, 1), date(2026, 7, 31)
        await w.db.run(LEASE, *w.lease(draft, *Y2026, place=w.chalet, status="DRAFT"))
        await w.db.refused("dates_in_order", CUSTOM_RENT, w.a, draft, july, june)
        await w.db.run(CUSTOM_RENT, w.a, draft, june, july)
        await w.db.refused("no_overlap", CUSTOM_RENT, w.a, draft, july, july)
        await w.db.refused("row-level security", CUSTOM_RENT, w.a, w.lease_id, june, july)

        # Fixed once the lease is active.
        await w.db.run("UPDATE app.leases SET status = 'ACTIVE' WHERE id = $1", draft)
        assert await w.db.run("DELETE FROM app.lease_custom_rents WHERE lease_id = $1", draft) == 0
        change = "UPDATE app.lease_custom_rents SET amount = 1"
        await w.db.refused("permission denied", change)

    world(rule)


def test_rent_changes(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        june, july = date(2026, 6, 1), date(2026, 7, 31)
        await w.db.refused("dates_in_order", RENT_CHANGE, w.a, w.lease_id, 1, july, june)
        await w.db.run(RENT_CHANGE, w.a, w.lease_id, 1, june, july)
        await w.db.refused("sequence_key", RENT_CHANGE, w.a, w.lease_id, 1, june, july)
        for change in (
            "UPDATE app.lease_rent_changes SET amount = 1",
            "DELETE FROM app.lease_rent_changes",
        ):
            await w.db.refused("permission denied", change)
        again = (
            "INSERT INTO app.rent_charges (organization_id, lease_id, sequence, period_start,"
            " period_end, due_date, amount, currency)"
            " VALUES ($1, $2, 13, $3, $4, $3, 600, 'USD')"
        )
        june_end = date(2026, 6, 30)
        await w.db.refused("one_per_period", again, w.a, w.lease_id, june, june_end)
        draft = uuid4()
        await w.db.run(LEASE, *w.lease(draft, *Y2026, place=w.chalet, status="DRAFT"))
        await w.db.refused("row-level security", RENT_CHANGE, w.a, draft, 1, june, july)

    world(rule)


def test_other_checks(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        for reason, sql in {
            "caza": "INSERT INTO app.properties (organization_id, type, caza, city)"
            " VALUES ($1, 'OFFICE', 'PARIS', 'x')",
            "phone": "INSERT INTO app.tenants (organization_id, full_name, phone)"
            " VALUES ($1, 'x', '70123456')",
            "expenses_property_or_building": "INSERT INTO app.expenses (organization_id, category,"
            " borne_by, amount, currency, incurred_on)"
            " VALUES ($1, 'WATER', 'LANDLORD', 10, 'USD', '2026-01-01')",
        }.items():
            await w.db.refused(reason, sql, w.a)
        await w.db.refused("fkey", "DELETE FROM app.properties WHERE id = $1", w.flat)

    world(rule)


def test_an_lbp_payment_on_usd_rent(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        refused, run = w.db.refused, w.db.run
        no_rate = w.payment(uuid4(), 9, 44_750_000, "LBP", None)
        await refused("payments_lbp_has_rate", PAYMENT, *no_rate)
        payment = await w.pay(100_000_000, "LBP", 89_500)
        rate = Decimal(89_500)
        first, second, third = w.charges[:3]

        def allocate(charge: UUID, usd: str, lbp: int, at: Decimal | None = rate) -> list[object]:
            return [w.a, payment, charge, Decimal(usd), Decimal(lbp), at]

        await run(ALLOCATION, *allocate(first, "500", 44_750_000))
        await refused("ALLOCATION_EXCEEDS_CHARGE", ALLOCATION, *allocate(first, "1", 89_500))
        wrong = allocate(second, "500", 40_000_000)
        await refused("ALLOCATION_RATE_MISMATCH", ALLOCATION, *wrong)
        missing = allocate(second, "500", 44_750_000, None)
        await refused("ALLOCATION_RATE_REQUIRED", ALLOCATION, *missing)
        await run(ALLOCATION, *allocate(second, "500", 44_750_000))
        too_much = allocate(third, "500", 44_750_000)
        await refused("ALLOCATION_EXCEEDS_PAYMENT", ALLOCATION, *too_much)
        credit = "SELECT credit_amount FROM app.payment_balances WHERE payment_id = $1"
        assert await w.db.value(credit, payment) == Decimal("10500000.00")
        await run(ALLOCATION, *allocate(third, "117.32", 10_500_000))
        left = "SELECT outstanding_amount FROM app.rent_charge_balances WHERE rent_charge_id = $1"
        assert await w.db.value(left, third) == Decimal("382.68")

    world(rule)


def test_voiding(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        payment = await w.pay(1000)
        for charge in w.charges[:2]:
            await w.db.run(ALLOCATION, w.a, payment, charge, Decimal(500), Decimal(500), None)
        void = "SET voided_at = now(), void_reason = 'mistake' WHERE id = $1"
        await w.db.refused(
            "payments_void_reason",
            "UPDATE app.payments SET voided_at = now() WHERE id = $1",
            payment,
        )

        assert await w.db.run(f"UPDATE app.rent_charges {void}", w.charges[1]) == 1
        credit = "SELECT credit_amount FROM app.payment_balances WHERE payment_id = $1"
        assert await w.db.value(credit, payment) == 500

        assert await w.db.run(f"UPDATE app.payments {void}", payment) == 1
        paid = "SELECT sum(paid_amount) FROM app.rent_charge_balances WHERE lease_id = $1"
        assert await w.db.value(paid, w.lease_id) == 0

        undo = "UPDATE app.payments SET voided_at = NULL, void_reason = NULL WHERE id = $1"
        assert await w.db.run(undo, payment) == 0
        late = (w.a, payment, w.charges[3], Decimal(1), Decimal(1), None)
        await w.db.refused("ALLOCATION_PAYMENT_UNAVAILABLE", ALLOCATION, *late)

    world(rule)


def test_receipt_numbers_are_unique(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        await w.pay(10)
        await w.db.refused("receipt_number", PAYMENT, *w.payment(uuid4(), 1, 10, "USD", None))

    world(rule)


def test_documents_and_readings(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        document = (
            "INSERT INTO app.documents (id, organization_id, type, {column} storage_path,"
            " file_name, uploaded_by_user_id) VALUES ($1, $2, $3, {value} $4, 'x.jpg', $5)"
        )
        plain = document.format(column="", value="")
        await w.db.refused("documents_", plain, uuid4(), w.a, "ID_CARD", str(uuid4()), w.landlord_a)
        on_lease = document.format(column="lease_id,", value=f"'{w.lease_id}',")
        await w.db.refused(
            "documents_parent_matches_type",
            *(on_lease, uuid4(), w.a, "ID_CARD", str(uuid4()), w.landlord_a),
        )
        bill = uuid4()
        await w.db.run(plain, bill, w.a, "INVOICE", str(uuid4()), w.landlord_a)
        await w.db.refused("documents_checked_file", "UPDATE app.documents SET status='AVAILABLE'")

        reading = (
            "INSERT INTO app.document_readings (organization_id, document_id, kind, model,"
            " prompt_version, requested_by_user_id) VALUES ($1, $2, 'EXPENSE_BILL', 'm', 'v1', $3)"
        )
        await w.db.run(reading, w.a, bill, w.landlord_a)
        await w.db.refused("document_readings_one_running", reading, w.a, bill, w.landlord_a)
        change = "UPDATE app.document_readings SET status = "
        await w.db.run(change + "'READY', extracted = '{}'")
        await w.db.refused("extracted_only_ready", change + "'DISCARDED'")
        await w.db.run("DELETE FROM app.documents WHERE id = $1", bill)
        assert await w.db.value("SELECT count(*) FROM app.document_readings") == 1

        receipt = document.format(column="payment_id,", value=f"'{await w.pay(10)}',")
        await w.db.run(receipt, uuid4(), w.a, "RECEIPT", str(uuid4()), w.landlord_a)
        assert await w.db.run("DELETE FROM app.documents WHERE type = 'RECEIPT'") == 0

    world(rule)


def test_tickets(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        await w.db.run(
            "INSERT INTO app.tickets (organization_id, property_id, opened_by_user_id, category,"
            " title) VALUES ($1, $2, $3, 'ELEVATOR', 'Stuck')",
            *(w.a, w.flat, w.landlord_a),
        )
        await w.db.refused("tickets_resolved_at", "UPDATE app.tickets SET status = 'RESOLVED'")

    world(rule)
