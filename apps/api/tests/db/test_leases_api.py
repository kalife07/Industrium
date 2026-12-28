"""Today is 15 June 2026 in these tests."""

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.core.errors import ApiError
from app.models import Payment
from tests.db.conftest import FakePrinter, Person
from tests.db.fake_storage import FakeStorage
from tests.db.test_dashboard_api import Books
from tests.db.test_documents_api import start, upload
from tests.db.test_properties_api import add as add_property
from tests.db.test_properties_api import code
from tests.db.test_tenants_api import add as add_tenant

LandlordMaker = Callable[..., Person]
Save = Callable[..., None]
AsOwner = Callable[..., Any]
YEAR = {"startDate": "2026-06-01", "endDate": "2027-05-31"}
TERMS = {
    **YEAR,
    "isSeasonal": False,
    "rentAmount": "500.00",
    "currency": "USD",
    "paymentFrequency": "MONTHLY",
}
SIGNED = {"signedOn": "2026-05-20"}
WHY = {"reason": "Entered by mistake"}
ACTIONS = (
    "SELECT string_agg(action, ' ' ORDER BY created_at) FROM app.audit_logs WHERE entity_id = $1"
)


def terms(person: Person, **changed: object) -> dict[str, object]:
    """For a new property and tenant, unless given."""
    links = {
        "propertyId": changed.get("propertyId") or add_property(person)["id"],
        "tenantId": changed.get("tenantId") or tenant_of(person),
    }
    return {**TERMS, **changed, **links}


def tenant_of(person: Person) -> str:
    return str(add_tenant(person)["id"])


def draft(person: Person, **changed: object) -> dict[str, Any]:
    response = person.post("/leases", terms(person, **changed))
    assert response.status_code == 201, response.text
    lease: dict[str, Any] = response.json()
    return lease


def act(person: Person, lease: dict[str, Any], action: str, **body: object) -> Any:
    return person.post(f"/leases/{lease['id']}/{action}", body)


def done(response: Any) -> dict[str, Any]:
    assert response.is_success, response.text
    body: dict[str, Any] = response.json()
    return body


def active(person: Person, **changed: object) -> dict[str, Any]:
    return done(act(person, draft(person, **changed), "activate", **SIGNED))


def read(person: Person, lease: dict[str, Any]) -> dict[str, Any]:
    return done(person.get(f"/leases/{lease['id']}"))


def charges(person: Person, lease: dict[str, Any]) -> list[dict[str, Any]]:
    page = done(person.get(f"/leases/{lease['id']}/rent-charges", pageSize="100"))
    rows: list[dict[str, Any]] = page["data"]
    return rows


def property_status(person: Person, lease: dict[str, Any]) -> str:
    return str(person.get(f"/properties/{lease['propertyId']}").json()["status"])


def field_error(response: Any) -> tuple[str, str]:
    assert code(response) == (422, "VALIDATION_ERROR"), response.text
    [field] = response.json()["details"]["fields"]
    return field["field"], field["code"]


# ---- drafts ----


def test_a_draft(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    body = terms(person, signedOn="2026-05-20")
    lease = done(person.post("/leases", body))
    assert {name: lease[name] for name in body} == body
    assert (lease["status"], lease["yearlyRent"]) == ("DRAFT", "6000.00")
    assert lease["protectedEndDate"] == "2029-05-31"
    assert lease["warnings"] == ["ENDS_INSIDE_PROTECTED_PERIOD"]
    empty = ("previousLeaseId", "renewalLeaseId", "terminatedOn", "contractDocumentId")
    assert [lease[name] for name in empty] == [None] * 4
    assert lease["tenant"] == {"id": body["tenantId"], "fullName": "Karim Haddad"}
    assert lease["property"]["id"] == body["propertyId"]
    assert read(person, lease) == lease
    assert as_owner(ACTIONS, UUID(lease["id"])) == "LEASE_CREATED"
    assert property_status(person, lease) == "VACANT"
    assert charges(person, lease) == []


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"endDate": "2026-05-31"}, ("endDate", "BEFORE_START")),
        ({"endDate": "2101-01-01"}, ("endDate", "LESS_THAN_EQUAL")),
        ({"rentAmount": "0"}, ("rentAmount", "GREATER_THAN")),
        ({"rentAmount": "-5.00"}, ("rentAmount", "VALUE_ERROR")),
        ({"rentAmount": "500.001"}, ("rentAmount", "VALUE_ERROR")),
        ({"rentAmount": "1e3"}, ("rentAmount", "VALUE_ERROR")),
        ({"rentAmount": "NaN"}, ("rentAmount", "VALUE_ERROR")),
        ({"rentAmount": 500.1}, ("rentAmount", "VALUE_ERROR")),
        ({"rentAmount": "9" * 17}, ("rentAmount", "VALUE_ERROR")),
        ({"rentAmount": "900.50", "currency": "LBP"}, ("rentAmount", "LBP_WITH_DECIMALS")),
        ({"currency": "EUR"}, ("currency", "ENUM")),
        ({"paymentFrequency": "WEEKLY"}, ("paymentFrequency", "ENUM")),
        ({"status": "ACTIVE"}, ("status", "EXTRA_FORBIDDEN")),
        ({"protectedEndDate": "2026-06-01"}, ("protectedEndDate", "EXTRA_FORBIDDEN")),
        ({"organizationId": str(uuid4())}, ("organizationId", "EXTRA_FORBIDDEN")),
    ],
)
def test_refused_terms(
    landlord: LandlordMaker, change: dict[str, object], error: tuple[str, str]
) -> None:
    person = landlord()
    lease = draft(person)
    links = {"propertyId": lease["propertyId"], "tenantId": lease["tenantId"]}
    assert field_error(person.post("/leases", {**TERMS, **links, **change})) == error
    assert field_error(person.patch(f"/leases/{lease['id']}", change)) == error
    assert read(person, lease) == lease


@pytest.mark.parametrize("missing", ["isSeasonal", "currency", "paymentFrequency", "rentAmount"])
def test_the_landlord_must_choose(landlord: LandlordMaker, missing: str) -> None:
    person = landlord()
    body = terms(person)
    del body[missing]
    assert field_error(person.post("/leases", body)) == (missing, "MISSING")
    assert person.patch(f"/leases/{draft(person)['id']}", {missing: None}).status_code == 422


@pytest.mark.parametrize("change", [{"startDate": "1992-07-23"}, {"signedOn": "1992-07-23"}])
def test_old_rent_is_refused(landlord: LandlordMaker, change: dict[str, str]) -> None:
    person = landlord()
    old = (422, "OLD_RENT_NOT_SUPPORTED")
    assert code(person.post("/leases", terms(person, **change))) == old
    lease = draft(person)
    assert code(person.patch(f"/leases/{lease['id']}", change)) == old
    first = {"startDate": "1992-07-24", "signedOn": "1992-07-24", "endDate": "1993-07-23"}
    assert draft(person, **first)["status"] == "DRAFT"
    if "signedOn" in change:
        assert code(act(person, lease, "activate", **change)) == old


def test_a_shorter_last_period_needs_its_own_amount(landlord: LandlordMaker) -> None:
    person = landlord()
    short = {"endDate": "2027-05-15"}
    refused = person.post("/leases", terms(person, **short))
    assert code(refused) == (422, "FINAL_PERIOD_AMOUNT_REQUIRED")
    assert refused.json()["details"] == {"periodStart": "2027-05-01", "periodEnd": "2027-05-15"}
    amount = {"finalPeriodAmount": "250.00"}
    not_allowed = (422, "FINAL_PERIOD_AMOUNT_NOT_ALLOWED")
    assert code(person.post("/leases", terms(person, **amount))) == not_allowed

    lease = draft(person, **short, **amount)
    path = f"/leases/{lease['id']}"
    assert code(person.patch(path, {"endDate": "2027-05-31"})) == not_allowed
    whole = {"endDate": "2027-05-31", "finalPeriodAmount": None}
    assert done(person.patch(path, whole))["finalPeriodAmount"] is None
    lbp = {"currency": "LBP", "rentAmount": "9000000", **short, "finalPeriodAmount": "1.5"}
    assert field_error(person.patch(path, lbp)) == ("finalPeriodAmount", "LBP_WITH_DECIMALS")


def test_changing_a_draft(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    lease = draft(person)
    path = f"/leases/{lease['id']}"
    assert done(person.patch(path, {"rentAmount": "500.00"})) == lease  # nothing changed
    other = {"propertyId": add_property(person)["id"], "tenantId": tenant_of(person)}
    changed = done(person.patch(path, {**other, "isSeasonal": True, "paymentFrequency": "ANNUAL"}))
    assert (changed["property"]["id"], changed["tenant"]["id"]) == tuple(other.values())
    assert (changed["yearlyRent"], changed["protectedEndDate"]) == ("500.00", None)
    assert changed["warnings"] == []
    assert as_owner(ACTIONS, UUID(lease["id"])) == "LEASE_CREATED LEASE_UPDATED"

    done(act(person, lease, "activate", **SIGNED))
    not_draft = (409, "LEASE_NOT_DRAFT")
    assert code(person.patch(path, {"rentAmount": "1.00"})) == not_draft
    assert code(act(person, lease, "activate")) == not_draft
    assert code(person.get(f"{path}/schedule-preview")) == not_draft
    contract = {"languagePair": "AR_FR", "prevailingLanguage": "ar"}
    assert code(act(person, lease, "contract", **contract)) == not_draft


@pytest.mark.parametrize(
    ("start_date", "end_date", "is_seasonal", "protected", "warnings"),
    [
        ("2026-07-01", "2027-06-30", False, "2029-06-30", ["ENDS_INSIDE_PROTECTED_PERIOD"]),
        ("2026-07-01", "2029-06-30", False, "2029-06-30", []),
        ("2026-07-01", "2030-06-30", False, "2029-06-30", ["REGISTRATION_NEEDED"]),
        ("2028-02-29", "2031-02-27", False, "2031-02-27", []),
        ("2026-07-01", "2026-09-30", True, None, []),
        ("2026-07-01", "2030-06-30", True, None, ["REGISTRATION_NEEDED"]),
    ],
)
def test_protected_end_date(
    landlord: LandlordMaker,
    start_date: str,
    end_date: str,
    is_seasonal: bool,
    protected: str | None,
    warnings: list[str],
) -> None:
    dates = {"startDate": start_date, "endDate": end_date, "isSeasonal": is_seasonal}
    lease = draft(landlord(), **dates)
    assert (lease["protectedEndDate"], lease["warnings"]) == (protected, warnings)


def test_an_archived_tenant_gets_no_lease(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = draft(person)
    tenant = f"/tenants/{lease['tenantId']}"
    done(person.post(f"{tenant}/archive", {}))
    archived = (409, "TENANT_ARCHIVED")
    assert code(person.post("/leases", terms(person, tenantId=lease["tenantId"]))) == archived
    assert code(act(person, lease, "activate", **SIGNED)) == archived
    assert read(person, lease) == lease
    done(person.post(f"{tenant}/restore", {}))
    done(act(person, lease, "activate", **SIGNED))


# ---- schedule ----


@pytest.mark.parametrize(
    ("frequency", "yearly", "due"),
    [
        ("QUARTERLY", "2000.00", ["2026-06-01", "2026-09-01", "2026-12-01", "2027-03-01"]),
        ("SEMI_ANNUAL", "1000.00", ["2026-06-01", "2026-12-01"]),
        ("ANNUAL", "500.00", ["2026-06-01"]),
    ],
)
def test_the_preview_is_what_activation_creates(
    landlord: LandlordMaker, frequency: str, yearly: str, due: list[str]
) -> None:
    person = landlord()
    lease = draft(person, paymentFrequency=frequency)
    preview = done(person.get(f"/leases/{lease['id']}/schedule-preview"))
    assert [charge["dueDate"] for charge in preview["charges"]] == due
    assert (preview["currency"], preview["total"], lease["yearlyRent"]) == ("USD", yearly, yearly)
    done(act(person, lease, "activate", **SIGNED))
    made = charges(person, lease)
    assert [{name: charge[name] for name in preview["charges"][0]} for charge in made] == (
        preview["charges"]
    )


def test_month_ends_and_a_short_last_period(landlord: LandlordMaker) -> None:
    person = landlord()
    dates = {"startDate": "2027-08-31", "endDate": "2028-03-15"}
    lease = draft(person, **dates, finalPeriodAmount="240.00")
    preview = done(person.get(f"/leases/{lease['id']}/schedule-preview"))
    assert [charge["dueDate"] for charge in preview["charges"]] == [
        *("2027-08-31", "2027-09-30", "2027-10-31", "2027-11-30"),
        *("2027-12-31", "2028-01-31", "2028-02-29"),
    ]
    last = preview["charges"][-1]
    assert (last["periodEnd"], last["amount"], preview["total"]) == (
        "2028-03-15",
        "240.00",
        "3240.00",
    )


def test_a_lease_that_started_before_the_app(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = draft(person, startDate="2025-07-01", endDate="2026-06-30")
    path = f"/leases/{lease['id']}/schedule-preview"
    preview = done(person.get(path, chargesFrom="2026-05-02"))
    assert [charge["sequence"] for charge in preview["charges"]] == [12]
    done(act(person, lease, "activate", **SIGNED, chargesFrom="2026-05-02"))
    assert [charge["dueDate"] for charge in charges(person, lease)] == ["2026-06-01"]

    settled = draft(person, startDate="2025-07-01", endDate="2026-06-30", paymentFrequency="ANNUAL")
    done(act(person, settled, "activate", **SIGNED, chargesFrom="2026-06-01"))
    assert charges(person, settled) == []


def test_charges_show_what_was_paid(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    books.pay(lease, books.charge(lease, "2026-04-01", 500), 500)
    books.pay(lease, books.charge(lease, "2026-05-01", 500), 200)
    books.charge(lease, "2026-06-15", 500)
    save(*books.rows)
    rows = charges(person, {"id": lease.id})
    calculated = ("paidAmount", "outstandingAmount", "paymentStatus", "isOverdue")
    assert [tuple(row[name] for name in calculated) for row in rows] == [
        ("500.00", "0.00", "PAID", False),
        ("200.00", "300.00", "PARTIAL", True),
        ("0.00", "500.00", "UNPAID", False),  # due today
    ]
    page = person.get(f"/leases/{lease.id}/rent-charges", page="2", pageSize="2").json()
    assert (len(page["data"]), page["meta"]["total"]) == (1, 3)


# ---- activation ----


def test_activation(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    lease = draft(person)
    unsigned = act(person, lease, "activate")
    assert code(unsigned) == (422, "LEASE_SIGNATURE_DATE_REQUIRED")
    tomorrow = act(person, lease, "activate", signedOn="2026-06-16")
    assert field_error(tomorrow) == ("signedOn", "IN_FUTURE")
    live = done(act(person, lease, "activate", signedOn="2026-06-15"))
    assert (live["status"], live["signedOn"]) == ("ACTIVE", "2026-06-15")
    assert len(charges(person, lease)) == 12
    assert property_status(person, lease) == "RENTED"
    current = person.get(f"/properties/{lease['propertyId']}").json()["currentLease"]
    assert current["id"] == lease["id"]
    assert as_owner(ACTIONS, UUID(lease["id"])) == "LEASE_CREATED LEASE_ACTIVATED"


def test_a_lease_that_starts_later_leaves_the_property_vacant(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person, startDate="2026-07-01", endDate="2027-06-30")
    assert property_status(person, lease) == "VACANT"
    renovated = add_property(person, status="UNDER_RENOVATION")["id"]
    later = active(person, propertyId=renovated, startDate="2026-07-01", endDate="2027-06-30")
    assert property_status(person, later) == "UNDER_RENOVATION"
    now = active(person, propertyId=add_property(person, status="UNDER_RENOVATION")["id"])
    assert property_status(person, now) == "RENTED"


def test_two_leases_never_cover_the_same_day(landlord: LandlordMaker) -> None:
    person = landlord()
    first = active(person)
    unit = first["propertyId"]
    clash = draft(person, propertyId=unit, startDate="2027-05-31", endDate="2028-05-30")
    assert code(act(person, clash, "activate", **SIGNED)) == (409, "LEASE_DATES_OVERLAP")
    assert (read(person, clash), charges(person, clash)) == (clash, [])
    after = draft(person, propertyId=unit, startDate="2027-06-01", endDate="2028-05-31")
    done(act(person, after, "activate", **SIGNED))  # the current tenant still has time to leave


def test_a_tenant_who_stayed_blocks_the_next_one(landlord: LandlordMaker) -> None:
    person = landlord()
    stayed = active(person, startDate="2025-06-01", endDate="2026-05-31")
    assert "PAST_AGREED_END" in stayed["warnings"]
    lease = draft(person, propertyId=stayed["propertyId"])
    refused = act(person, lease, "activate", **SIGNED)
    assert code(refused) == (409, "PROPERTY_STILL_OCCUPIED")
    assert refused.json()["details"] == {"leaseId": stayed["id"]}
    # Entering an even older lease, for the records, is no problem. It must be ended too.
    older = {"startDate": "2024-06-01", "endDate": "2025-05-31"}
    record = active(person, propertyId=stayed["propertyId"], **older)
    done(act(person, stayed, "end", confirmProtectedPeriod=True))
    assert act(person, lease, "activate", **SIGNED).json()["details"] == {"leaseId": record["id"]}
    done(act(person, record, "end", confirmProtectedPeriod=True))
    done(act(person, lease, "activate", **SIGNED))


# ---- renewal ----

NEXT = {"endDate": "2027-05-31", "rentAmount": "500.00"}


def test_a_renewal_that_has_started(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    old = active(person, startDate="2025-06-01", endDate="2026-05-31")
    new = done(act(person, old, "renew", **NEXT))
    copied = ("propertyId", "tenantId", "isSeasonal", "currency", "paymentFrequency")
    assert [new[name] for name in copied] == [old[name] for name in copied]
    assert (new["status"], new["previousLeaseId"]) == ("DRAFT", old["id"])
    assert (new["startDate"], new["endDate"]) == ("2026-06-01", "2027-05-31")
    assert new["protectedEndDate"] == old["protectedEndDate"] == "2028-05-31"
    assert new["warnings"] == ["ENDS_INSIDE_PROTECTED_PERIOD"]
    assert read(person, old)["renewalLeaseId"] == new["id"]

    again = act(person, old, "renew", **NEXT)
    assert code(again) == (409, "LEASE_ALREADY_RENEWED")
    for fixed in ("propertyId", "tenantId"):
        other = {"propertyId": add_property(person)["id"], "tenantId": tenant_of(person)}
        moved = person.patch(f"/leases/{new['id']}", {fixed: other[fixed]})
        assert field_error(moved) == (fixed, "SET_BY_RENEWAL")
    early = person.patch(f"/leases/{new['id']}", {"startDate": "2026-05-31"})
    assert field_error(early) == ("startDate", "BEFORE_PREVIOUS_END")

    done(act(person, new, "activate", **SIGNED))
    assert read(person, old)["status"] == "ENDED"
    assert property_status(person, new) == "RENTED"
    assert as_owner(ACTIONS, UUID(old["id"])).endswith("LEASE_ENDED")
    assert code(act(person, old, "renew", **NEXT)) == (409, "LEASE_ALREADY_RENEWED")

    # Redoing it: the old lease is open again, and can be renewed again.
    done(act(person, new, "cancel", **WHY))
    reopened = read(person, old)
    assert (reopened["status"], reopened["renewalLeaseId"]) == ("ACTIVE", None)
    assert property_status(person, old) == "RENTED"
    assert as_owner(ACTIONS, UUID(old["id"])).endswith("LEASE_REOPENED")
    done(act(person, old, "renew", **NEXT))


def test_a_renewal_that_starts_later(landlord: LandlordMaker) -> None:
    person = landlord()
    old = active(person)
    later = {"endDate": "2028-05-31", "rentAmount": "500.00"}
    new = done(act(person, old, "renew", **later))
    done(act(person, new, "activate", **SIGNED))
    assert read(person, old)["status"] == "ACTIVE"
    renewed = (409, "LEASE_ALREADY_RENEWED")
    leave = {"terminatedOn": "2026-06-10", "reason": "Left", "confirmProtectedPeriod": True}
    assert code(act(person, old, "terminate", **leave)) == renewed
    assert code(act(person, old, "cancel", **WHY)) == renewed
    done(act(person, new, "cancel", **WHY))
    done(act(person, old, "terminate", **leave))
    assert code(act(person, old, "renew", **later)) == (409, "LEASE_NOT_RENEWABLE")


def test_a_lease_ended_by_hand_stays_ended(landlord: LandlordMaker) -> None:
    person = landlord()
    old = active(person, startDate="2025-06-01", endDate="2026-05-31")
    done(act(person, old, "end", confirmProtectedPeriod=True))
    assert property_status(person, old) == "VACANT"
    new = done(act(person, old, "renew", **NEXT))
    done(act(person, new, "activate", **SIGNED))
    done(act(person, new, "cancel", **WHY))
    assert read(person, old)["status"] == "ENDED"
    assert property_status(person, old) == "VACANT"


def test_a_renewal_of_a_lease_that_was_closed_early(landlord: LandlordMaker) -> None:
    person = landlord()
    old = active(person)
    new = done(act(person, old, "renew", endDate="2028-05-31", rentAmount="500.00"))
    leave = {"terminatedOn": "2026-06-10", "reason": "Left", "confirmProtectedPeriod": True}
    done(act(person, old, "terminate", **leave))  # a draft renewal stops nothing
    assert code(act(person, new, "activate", **SIGNED)) == (409, "LEASE_NOT_RENEWABLE")


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"rentAmount": "500.00"}, False),
        ({"rentAmount": "400.00"}, False),
        ({"rentAmount": "500.01"}, True),
        ({"rentAmount": "1500.00", "paymentFrequency": "QUARTERLY"}, False),
        ({"rentAmount": "1501.00", "paymentFrequency": "QUARTERLY"}, True),
        ({"rentAmount": "100", "currency": "LBP"}, True),
    ],
)
def test_a_higher_rent_inside_the_protected_period(
    landlord: LandlordMaker, change: dict[str, str], expected: bool
) -> None:
    person = landlord()
    old = active(person)
    new = done(act(person, old, "renew", endDate="2028-05-31", **change))
    assert ("RENT_CHANGED_INSIDE_PROTECTED_PERIOD" in new["warnings"]) is expected


def test_a_renewal_after_the_protected_period_starts_a_new_one(landlord: LandlordMaker) -> None:
    person = landlord()
    old = active(person, endDate="2029-05-31")
    new = done(act(person, old, "renew", endDate="2030-05-31", rentAmount="900.00"))
    assert (new["startDate"], new["protectedEndDate"]) == ("2029-06-01", "2032-05-31")
    assert new["warnings"] == ["ENDS_INSIDE_PROTECTED_PERIOD"]


# ---- the end of a lease ----


def test_ending_a_lease(landlord: LandlordMaker) -> None:
    person = landlord()
    assert code(act(person, active(person), "end")) == (409, "LEASE_NOT_YET_ENDED")
    lease = active(person, startDate="2025-06-16", endDate="2026-06-15")
    refused = act(person, lease, "end")
    assert code(refused) == (409, "PROTECTED_PERIOD_CONFIRMATION_REQUIRED")
    assert refused.json()["details"] == {"protectedEndDate": "2028-06-15"}
    ended = done(act(person, lease, "end", confirmProtectedPeriod=True))
    assert (ended["status"], ended["warnings"]) == ("ENDED", [])
    assert property_status(person, lease) == "VACANT"
    assert len(charges(person, lease)) == 12
    not_active = (409, "LEASE_NOT_ACTIVE")
    assert code(act(person, lease, "end")) == not_active
    leave = {"terminatedOn": "2026-06-10", "reason": "Left"}
    assert code(act(person, lease, "terminate", **leave)) == not_active
    assert code(act(person, lease, "cancel", **WHY)) == (409, "LEASE_NOT_CANCELLABLE")

    # No question when nothing is protected any more.
    done(act(person, active(person, startDate="2023-06-16", endDate="2026-06-15"), "end"))
    summer = {"startDate": "2025-06-16", "endDate": "2026-06-15", "isSeasonal": True}
    done(act(person, active(person, **summer), "end"))


def test_terminating_a_lease(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    lease = active(person, startDate="2026-04-01", endDate="2027-03-31")
    leave = {"terminatedOn": "2026-05-31", "reason": "Moved abroad"}
    for wrong, problem in (("2026-06-16", "IN_FUTURE"), ("2026-03-31", "BEFORE_START")):
        response = act(person, lease, "terminate", **leave | {"terminatedOn": wrong})
        assert field_error(response) == ("terminatedOn", problem)
    assert field_error(act(person, lease, "terminate", terminatedOn="2026-05-31")) == (
        "reason",
        "MISSING",
    )
    confirm = (409, "PROTECTED_PERIOD_CONFIRMATION_REQUIRED")
    assert code(act(person, lease, "terminate", **leave)) == confirm
    closed = done(act(person, lease, "terminate", **leave, confirmProtectedPeriod=True))
    assert (closed["status"], closed["terminatedOn"]) == ("TERMINATED", "2026-05-31")
    assert property_status(person, lease) == "VACANT"

    rows = charges(person, lease)
    assert [row["voidedAt"] is None for row in rows] == [True, True] + [False] * 10
    assert (rows[1]["paidAmount"], rows[1]["voidReason"]) == ("0.00", None)
    voided = rows[2]
    assert voided["voidReason"] == "Moved abroad"
    calculated = ("paidAmount", "outstandingAmount", "paymentStatus", "isOverdue")
    assert [voided[name] for name in calculated] == [None] * 4
    log = "SELECT changes->>'reason' FROM app.audit_logs WHERE action = $1 AND entity_id = $2"
    assert as_owner(log, "LEASE_TERMINATED", UUID(lease["id"])) == "Moved abroad"

    # The property is free from the next day.
    done(act(person, draft(person, propertyId=lease["propertyId"]), "activate", **SIGNED))

    past = active(person, startDate="2025-06-01", endDate="2026-05-31")
    late = act(person, past, "terminate", terminatedOn="2026-05-31", reason="Left")
    assert code(late) == (409, "LEASE_PAST_END")


def test_cancelling_a_lease(landlord: LandlordMaker) -> None:
    person = landlord()
    unused = draft(person)
    assert field_error(act(person, unused, "cancel")) == ("reason", "MISSING")
    assert done(act(person, unused, "cancel", **WHY))["status"] == "CANCELLED"
    wrong = active(person)
    assert done(act(person, wrong, "cancel", **WHY))["status"] == "CANCELLED"
    assert {row["voidReason"] for row in charges(person, wrong)} == {WHY["reason"]}
    assert property_status(person, wrong) == "VACANT"
    done(act(person, draft(person, propertyId=wrong["propertyId"]), "activate", **SIGNED))


def test_a_lease_with_payments_is_not_cancelled(
    landlord: LandlordMaker, save: Save, as_owner: AsOwner
) -> None:
    person = landlord()
    books = Books(person)
    paid = books.lease("Karim Haddad")
    books.pay(paid, books.charge(paid, "2026-05-01", 500), 500)
    # The same tenant's other lease, paid with money left over from the first one.
    second = books.lease("Karim Haddad")
    second.tenant_id = paid.tenant_id
    books.pay(paid, books.charge(second, "2026-05-01", 500), 500)
    save(*books.rows)
    for lease in (paid, second):
        refused = act(person, {"id": lease.id}, "cancel", **WHY)
        assert code(refused) == (409, "LEASE_HAS_PAYMENTS")
    payments = [row for row in books.rows if isinstance(row, Payment)]
    for payment in payments:
        as_owner(
            "UPDATE app.payments SET voided_at = now(), void_reason = 'x' WHERE id = $1", payment.id
        )
    for lease in (paid, second):
        done(act(person, {"id": lease.id}, "cancel", **WHY))


# ---- the contract ----

BOTH = {"languagePair": "AR_FR", "prevailingLanguage": "ar"}


def test_the_contract(
    landlord: LandlordMaker, storage: FakeStorage, printer: FakePrinter, as_owner: AsOwner
) -> None:
    person = landlord()
    lease = draft(person)
    path = f"/leases/{lease['id']}"
    document = done(act(person, lease, "contract", **BOTH))
    assert (document["type"], document["leaseId"]) == ("LEASE_CONTRACT", lease["id"])
    assert document["fileName"] == "lease-2026-06-01.pdf"
    [stored] = storage.files
    assert stored.endswith(f"/{document['id']}.pdf")
    [page] = printer.pages
    assert "Cedar Rentals" in page
    assert "Karim Haddad" in page

    made = read(person, lease)
    columns = ("templateVersion", "languagePair", "prevailingLanguage", "contractDocumentId")
    assert [made[name] for name in columns] == ["v1-draft", "AR_FR", "ar", document["id"]]
    # The signature date is left blank on paper, so entering it changes nothing.
    assert done(person.patch(path, SIGNED))["contractDocumentId"] == document["id"]
    assert done(person.patch(path, {"rentAmount": "501.00"}))["contractDocumentId"] is None
    assert read(person, lease)["templateVersion"] is None

    second = done(act(person, lease, "contract", languagePair="AR_EN", prevailingLanguage="en"))
    assert read(person, lease)["contractDocumentId"] == second["id"]
    assert code(person.delete(f"/documents/{second['id']}")) == (409, "DOCUMENT_NOT_DELETABLE")
    live = done(act(person, lease, "activate", signedOn="2026-06-01"))
    assert live["contractDocumentId"] == second["id"]
    assert "LEASE_CONTRACT_CREATED" in as_owner(ACTIONS, UUID(lease["id"]))


def test_the_prevailing_language_is_one_of_the_two(landlord: LandlordMaker) -> None:
    person = landlord()
    wrong = act(person, draft(person), "contract", languagePair="AR_FR", prevailingLanguage="en")
    assert code(wrong) == (422, "VALIDATION_ERROR")


def test_a_contract_that_could_not_be_printed(
    landlord: LandlordMaker, printer: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(_: object) -> bytes:
        raise ApiError(503, "PDF_UNAVAILABLE", "")  # type: ignore[arg-type]

    monkeypatch.setattr(printer, "pdf", fail)
    person = landlord()
    lease = draft(person)
    assert code(act(person, lease, "contract", **BOTH)) == (503, "PDF_UNAVAILABLE")
    assert read(person, lease) == lease


def test_the_lessor_is_the_owner_if_there_is_one(
    landlord: LandlordMaker, printer: FakePrinter
) -> None:
    person = landlord()
    unit = add_property(person, ownerName="Samir <Example>", ownerPhone="+96170000200")
    done(act(person, draft(person, propertyId=unit["id"]), "contract", **BOTH))
    [page] = printer.pages
    assert "Le bailleur : <bdi>Samir &lt;Example&gt;</bdi>" in page
    assert "Gestionnaire du bien : <bdi>Cedar Rentals</bdi>" in page


def test_signed_copies(landlord: LandlordMaker, storage: FakeStorage) -> None:
    person = landlord()
    lease = active(person)
    copy = done(upload(person, storage, type="SIGNED_LEASE", leaseId=lease["id"]))
    listed = person.get("/documents", leaseId=lease["id"], type="SIGNED_LEASE").json()
    assert listed["data"] == [copy]


# ---- lists and isolation ----


def test_lists(landlord: LandlordMaker) -> None:
    person = landlord()
    first = active(person, startDate="2025-06-01", endDate="2026-05-31")
    second = active(person)
    third = draft(person, tenantId=first["tenantId"], propertyId=second["propertyId"])

    def ids(**filters: str) -> list[str]:
        return [lease["id"] for lease in person.get("/leases", **filters).json()["data"]]

    assert ids() == [third["id"], second["id"], first["id"]]
    assert ids(status="DRAFT") == [third["id"]]
    assert ids(tenantId=first["tenantId"]) == [third["id"], first["id"]]
    assert ids(propertyId=second["propertyId"]) == [third["id"], second["id"]]
    assert ids(endsBefore="2026-06-01") == [first["id"]]
    assert ids(endsBefore="2026-05-31") == []
    assert ids(page="2", pageSize="2") == [first["id"]]
    assert person.get("/leases").json()["data"][2] == read(person, first)
    assert person.get("/leases", status="OPEN").status_code == 422


def test_another_organization_reaches_nothing(
    landlord: LandlordMaker, storage: FakeStorage
) -> None:
    owner, stranger = landlord(), landlord("Stranger")
    lease = draft(owner)
    contract = done(act(owner, lease, "contract", **BOTH))
    lease = read(owner, lease)
    path = f"/leases/{lease['id']}"
    missing = (404, "NOT_FOUND")
    leave = {"terminatedOn": "2026-06-10", "reason": "Left"}
    assert code(stranger.get(path)) == missing
    assert code(stranger.get(f"{path}/schedule-preview")) == missing
    assert code(stranger.get(f"{path}/rent-charges")) == missing
    assert code(stranger.patch(path, {"rentAmount": "1.00"})) == missing
    for action, body in {
        "activate": SIGNED,
        "renew": NEXT,
        "end": {},
        "terminate": leave,
        "cancel": WHY,
        "contract": BOTH,
    }.items():
        assert code(act(stranger, lease, action, **body)) == missing, action
    assert code(start(stranger, type="SIGNED_LEASE", leaseId=lease["id"])) == missing
    assert code(stranger.get(f"/documents/{contract['id']}/download-url")) == missing
    assert stranger.get("/leases").json()["data"] == []
    assert stranger.get("/leases", tenantId=lease["tenantId"]).json()["data"] == []

    # Nor can a lease be linked to someone else's property or tenant.
    own = draft(stranger)
    for name in ("propertyId", "tenantId"):
        assert code(stranger.post("/leases", terms(stranger, **{name: lease[name]}))) == missing
        assert code(stranger.patch(f"/leases/{own['id']}", {name: lease[name]})) == missing
    assert read(owner, lease) == lease
    assert read(stranger, own) == own
