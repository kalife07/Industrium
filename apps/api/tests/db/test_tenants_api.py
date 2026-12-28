from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.models import TenantInvitation
from app.models.enums import Currency, LeaseStatus
from tests.db.conftest import Person
from tests.db.fake_storage import FakeStorage
from tests.db.test_dashboard_api import VOIDED, Books
from tests.db.test_documents_api import start, upload
from tests.db.test_properties_api import code
from tests.images import PDF

LandlordMaker = Callable[..., Person]
Save = Callable[..., None]
AsOwner = Callable[..., Any]
SIMPLE = {"fullName": "Karim Haddad", "phone": "+9613123456"}
FULL = {
    **SIMPLE,
    "fullNameAr": "كريم حداد",
    "email": "karim@example.test",
    "nationality": "LB",
    "idDocumentType": "ID_CARD",
    "idDocumentNumber": "000012345678",
    "emergencyContactName": "Salma Haddad",
    "emergencyContactPhone": "+96170000001",
}
ACTIONS = (
    "SELECT string_agg(action, ' ' ORDER BY created_at) FROM app.audit_logs WHERE entity_id = $1"
)
NOTHING = [
    {"currency": currency, "outstanding": "0.00", "overdue": "0.00", "credit": "0.00"}
    for currency in ("USD", "LBP")
]


def add(person: Person, **fields: object) -> dict[str, Any]:
    response = person.post("/tenants", {**SIMPLE, **fields})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def names(person: Person, **filters: str) -> list[str]:
    return [tenant["fullName"] for tenant in person.get("/tenants", **filters).json()["data"]]


def test_creating_a_tenant(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    tenant = add(person, **FULL)
    assert {name: tenant[name] for name in FULL} == FULL
    assert (tenant["currentLeases"], tenant["hasLeases"]) == ([], False)
    assert (tenant["archivedAt"], tenant["balances"]) == (None, NOTHING)
    assert person.get(f"/tenants/{tenant['id']}").json() == tenant
    assert as_owner(ACTIONS, UUID(tenant["id"])) == "TENANT_CREATED"
    assert add(person)["idDocumentNumber"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"fullName": " "},
        {"phone": "03123456"},
        {"email": "karim"},
        {"nationality": "Lebanese"},
        {"idDocumentType": "ID_CARD"},
        {"idDocumentNumber": "1234"},
        {"idDocumentType": None, "idDocumentNumber": "1234"},
        {"idDocumentType": "DRIVING_LICENCE", "idDocumentNumber": "1234"},
        {"emergencyContactPhone": "123"},
        {"archivedAt": "2026-01-01T00:00:00Z"},
        {"userId": str(uuid4())},
        {"organizationId": str(uuid4())},
    ],
)
def test_refused_values(landlord: LandlordMaker, change: dict[str, object]) -> None:
    person = landlord()
    tenant = add(person)
    for response in (
        person.post("/tenants", {**SIMPLE, **change}),
        person.patch(f"/tenants/{tenant['id']}", change),
    ):
        assert code(response) == (422, "VALIDATION_ERROR")
        assert "1234" not in response.text  # an ID number is never sent back in an error
    assert person.get(f"/tenants/{tenant['id']}").json() == tenant


def test_changing_a_tenant_never_logs_the_id_number(
    landlord: LandlordMaker, as_owner: AsOwner
) -> None:
    person = landlord()
    tenant = add(person, **FULL)
    path = f"/tenants/{tenant['id']}"
    passport = {"idDocumentType": "PASSPORT", "idDocumentNumber": "RL7654321"}
    changed = person.patch(path, {**passport, "email": None})
    assert changed.status_code == 200
    assert {name: changed.json()[name] for name in FULL} == {**FULL, **passport, "email": None}
    assert changed.json()["updatedAt"] > tenant["updatedAt"]

    log = "SELECT changes::text FROM app.audit_logs WHERE entity_id = $1 AND action = $2"
    changes = as_owner(log, UUID(tenant["id"]), "TENANT_UPDATED")
    assert '"id_document_number": {"changed": true}' in changes
    assert "karim@example.test" in changes
    assert "12345678" not in changes
    assert "7654321" not in changes

    assert person.patch(path, {"fullName": None}).status_code == 422
    assert person.patch(path, {"phone": None}).status_code == 422
    cleared = person.patch(path, {"idDocumentType": None, "idDocumentNumber": None}).json()
    assert (cleared["idDocumentType"], cleared["idDocumentNumber"]) == (None, None)


def test_the_list_masks_id_numbers(landlord: LandlordMaker) -> None:
    person = landlord()
    masked = {"000012345678": "•••5678", "123456": "•••456", "12": "•••2", "7": "•••"}
    for number in masked:
        add(person, fullName=number, idDocumentType="PASSPORT", idDocumentNumber=number)
    listed = person.get("/tenants")
    assert {t["fullName"]: t["idDocumentNumber"] for t in listed.json()["data"]} == masked


def test_order_and_search(landlord: LandlordMaker) -> None:
    person = landlord()
    add(person, fullName="omar Trading", phone="+96170123456")
    add(person, fullName="Karim Haddad", fullNameAr="كريم حداد")
    add(person, fullName="100% Coffee", phone="+33612345678")
    everyone = ["100% Coffee", "Karim Haddad", "omar Trading"]
    assert names(person) == everyone
    for words, expected in {
        "KARIM": ["Karim Haddad"],
        "حداد": ["Karim Haddad"],
        "%": ["100% Coffee"],
        "_": [],
        "03/123 456": ["Karim Haddad"],
        "٠٣ ١٢٣": ["Karim Haddad"],
        "00961 70": ["omar Trading"],
        "+33 6": ["100% Coffee"],
        "100": ["100% Coffee"],
        "karim 03": [],
        "0": ["100% Coffee"],  # by name: too little to look for in phone numbers
        " ": everyone,
    }.items():
        assert names(person, q=words) == expected, words
    page = person.get("/tenants", page="2", pageSize="2").json()
    assert [tenant["fullName"] for tenant in page["data"]] == ["omar Trading"]
    assert page["meta"] == {"page": 2, "pageSize": 2, "total": 3}
    assert person.get("/tenants", organizationId=str(uuid4())).status_code == 422


def test_leases_and_balances(landlord: LandlordMaker, save: Save) -> None:
    """Today is 15 June 2026."""
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    paid = books.charge(lease, "2026-04-01", 500)
    books.pay(lease, paid, 500)
    partly = books.charge(lease, "2026-05-01", 500)
    books.pay(lease, partly, 200)
    books.charge(lease, "2026-06-15", 500)  # due today, so owed but not overdue
    books.charge(lease, "2026-07-01", 500)
    books.charge(lease, "2026-03-01", 500, **VOIDED)
    other = books.lease("Karim Haddad", currency=Currency.LBP)
    other.tenant_id = lease.tenant_id
    books.charge(other, "2026-06-01", 9_000_000)
    stranger = books.lease("Maya Khoury")
    books.charge(stranger, "2026-01-01", 500)
    later = books.lease("Later", start="2026-07-01", end="2027-06-30")
    draft = books.lease("Draft", status=LeaseStatus.DRAFT)
    save(*books.rows)

    tenant = person.get(f"/tenants/{lease.tenant_id}").json()
    assert tenant["balances"] == [
        {"currency": "USD", "outstanding": "800.00", "overdue": "300.00", "credit": "0.00"},
        {"currency": "LBP", "outstanding": "9000000.00", "overdue": "9000000.00", "credit": "0.00"},
    ]
    assert {item["id"] for item in tenant["currentLeases"]} == {str(lease.id), str(other.id)}
    assert tenant["currentLeases"][0]["property"].keys() == {
        "id",
        "type",
        "reference",
        "building",
        "city",
    }
    for one in (later, draft):
        tenant = person.get(f"/tenants/{one.tenant_id}").json()
        assert (tenant["currentLeases"], tenant["hasLeases"]) == ([], True)

    listed = {t["id"]: t["currentLeases"] for t in person.get("/tenants").json()["data"]}
    assert len(listed[str(lease.tenant_id)]) == 2
    assert [item["id"] for item in listed[str(stranger.tenant_id)]] == [str(stranger.id)]
    assert listed[str(later.tenant_id)] == []


def test_money_left_over_is_credit(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    books.pay(lease, books.charge(lease, "2026-05-01", 500), 500)
    payment, allocation = books.rows[-2:]
    payment.amount = 650  # type: ignore[attr-defined]
    assert allocation.amount_in_payment_currency == 500  # type: ignore[attr-defined]
    save(*books.rows)
    usd, lbp = person.get(f"/tenants/{lease.tenant_id}").json()["balances"]
    assert usd == {"currency": "USD", "outstanding": "0.00", "overdue": "0.00", "credit": "150.00"}
    assert lbp == NOTHING[1]


def test_a_renewal_that_starts_today_shows_once(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    books = Books(person)
    old = books.lease("Karim Haddad", start="2025-06-15", end="2026-06-14")
    new = books.lease("Karim Haddad", start="2026-06-15", end="2027-06-14", renews=old)
    save(*books.rows)
    [tenant] = person.get("/tenants").json()["data"]
    assert [item["id"] for item in tenant["currentLeases"]] == [str(new.id)]


def test_deleting_a_tenant_who_never_had_a_lease(
    landlord: LandlordMaker, storage: FakeStorage, save: Save, as_owner: AsOwner
) -> None:
    person = landlord()
    tenant = UUID(add(person)["id"])
    path = f"/tenants/{tenant}"
    upload(person, storage, type="PASSPORT", tenantId=str(tenant))
    unfinished = start(person, type="ID_CARD", tenantId=str(tenant)).json()
    storage.receive(unfinished["uploadUrl"], PDF)
    save(
        TenantInvitation(
            organization_id=Books(person).organization,
            tenant_id=tenant,
            token_hash=str(tenant),
            expires_at=VOIDED["voided_at"],
        )
    )
    assert len(storage.files) == 2
    deleted = person.delete(path)
    assert (deleted.status_code, deleted.content) == (204, b"")
    assert storage.files == {}  # no copy of the passport is left behind
    assert as_owner("SELECT count(*) FROM app.documents WHERE tenant_id = $1", tenant) == 0
    assert as_owner("SELECT count(*) FROM app.tenant_invitations WHERE tenant_id = $1", tenant) == 0
    assert code(person.get(path)) == code(person.delete(path)) == (404, "NOT_FOUND")
    assert as_owner(ACTIONS, tenant) == "TENANT_CREATED TENANT_DELETED"


@pytest.mark.parametrize("status", [LeaseStatus.DRAFT, LeaseStatus.ENDED, LeaseStatus.CANCELLED])
def test_a_tenant_with_any_lease_is_kept(
    landlord: LandlordMaker, storage: FakeStorage, save: Save, status: LeaseStatus
) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad", status=status)
    save(*books.rows)
    path = f"/tenants/{lease.tenant_id}"
    copy = upload(person, storage, type="PASSPORT", tenantId=str(lease.tenant_id)).json()
    assert code(person.delete(path)) == (409, "TENANT_IN_USE")
    assert len(storage.files) == 1  # a refused deletion removes nothing
    assert person.get("/documents", tenantId=str(lease.tenant_id)).json()["data"] == [copy]
    assert person.post(f"{path}/archive", {}).json()["archivedAt"] is not None


def test_archiving_and_restoring(landlord: LandlordMaker, save: Save, as_owner: AsOwner) -> None:
    person = landlord()
    books = Books(person)
    past = books.lease("Karim Haddad", status=LeaseStatus.ENDED)
    books.charge(past, "2026-05-01", 500)
    save(*books.rows)
    add(person, fullName="Maya Khoury")
    path = f"/tenants/{past.tenant_id}"

    first = person.post(f"{path}/archive", {}).json()
    assert person.post(f"{path}/archive", {}).json() == first  # a second click changes nothing
    assert names(person) == ["Maya Khoury"]
    assert names(person, archived="true") == ["Karim Haddad"]
    assert person.get(path).json()["balances"][0]["overdue"] == "500.00"  # still owed

    restored = person.post(f"{path}/restore", {}).json()
    assert (restored["archivedAt"], restored["hasLeases"]) == (None, True)
    assert person.post(f"{path}/restore", {}).json() == restored
    assert names(person) == ["Karim Haddad", "Maya Khoury"]
    assert names(person, archived="true") == []
    assert as_owner(ACTIONS, past.tenant_id) == "TENANT_ARCHIVED TENANT_RESTORED"


def test_a_tenant_with_an_active_lease_is_not_archived(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    books = Books(person)
    current = books.lease("Karim Haddad")
    later = books.lease("Later", start="2026-07-01", end="2027-06-30")
    save(*books.rows)
    for lease in (current, later):
        path = f"/tenants/{lease.tenant_id}"
        assert code(person.post(f"{path}/archive", {})) == (409, "TENANT_HAS_ACTIVE_LEASE")
        assert person.get(path).json()["archivedAt"] is None


def test_another_organization_reaches_nothing(
    landlord: LandlordMaker, storage: FakeStorage
) -> None:
    owner, stranger = landlord(), landlord("Stranger")
    tenant = add(owner, **FULL)
    copy = upload(owner, storage, type="ID_CARD", tenantId=tenant["id"]).json()
    path = f"/tenants/{tenant['id']}"
    missing = (404, "NOT_FOUND")
    assert code(stranger.get(path)) == missing
    assert code(stranger.patch(path, {"fullName": "Stolen"})) == missing
    assert code(stranger.delete(path)) == missing
    assert code(stranger.post(f"{path}/archive", {})) == missing
    assert code(stranger.post(f"{path}/restore", {})) == missing
    assert code(start(stranger, type="ID_CARD", tenantId=tenant["id"])) == missing
    assert code(stranger.get(f"/documents/{copy['id']}/download-url")) == missing
    assert stranger.get("/tenants").json()["data"] == []
    assert stranger.get("/documents", tenantId=tenant["id"]).json()["data"] == []
    assert owner.get(path).json() == tenant
