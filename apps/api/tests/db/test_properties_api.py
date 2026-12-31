from collections.abc import Callable
from datetime import date, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.models import Expense
from app.models.enums import (
    CostBearer,
    Currency,
    ExpenseCategory,
    LeaseStatus,
    PropertyStatus,
    PropertyType,
)
from tests.db.conftest import Person
from tests.db.test_dashboard_api import Books

LandlordMaker = Callable[..., Person]
Save = Callable[..., None]
FLAT = {"type": "APARTMENT", "caza": "METN", "city": "Dbayeh"}
FULL = {
    **FLAT,
    "status": "UNDER_RENOVATION",
    "reference": "A1",
    "neighborhood": "Naccache",
    "building": "Cedar",
    "floor": "GF",
    "areaM2": "140.50",
    "parkingSpaces": 2,
    "hasStorage": True,
    "ownerName": "Rana Example",
    "ownerNameAr": "رنا مثال",
    "ownerPhone": "+96170123456",
    "cadastralZone": "Dbayeh",
    "parcelNumber": "1234",
    "sectionNumber": "7",
    "notes": "Sea view",
}


def add(person: Person, **fields: object) -> dict[str, Any]:
    response = person.post("/properties", {**FLAT, **fields})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def found(person: Person, **filters: str) -> list[str]:
    return [unit["reference"] for unit in person.get("/properties", **filters).json()["data"]]


def test_creating_a_property(landlord: LandlordMaker, as_owner: Callable[..., Any]) -> None:
    person = landlord()
    unit = add(person, **FULL)
    assert {name: unit[name] for name in FULL} == FULL
    assert unit["currentLease"] is None
    assert person.get(f"/properties/{unit['id']}").json() == unit
    log = "SELECT action FROM app.audit_logs WHERE entity_id = $1"
    assert as_owner(log, UUID(unit["id"])) == "PROPERTY_CREATED"

    simple = add(person)
    assert (simple["status"], simple["parkingSpaces"], simple["hasStorage"]) == ("VACANT", 0, False)
    assert simple["reference"] is None
    add(person)  # any number of properties without a reference


@pytest.mark.parametrize(
    "change",
    [
        {"status": "RENTED"},
        {"type": "VILLA"},
        {"caza": "PARIS"},
        {"city": " "},
        {"areaM2": "0"},
        {"areaM2": "12.345"},
        {"areaM2": "1000000"},
        {"parkingSpaces": -1},
        {"ownerPhone": "70123456"},
        {"organizationId": str(uuid4())},
    ],
)
def test_refused_values(landlord: LandlordMaker, change: dict[str, object]) -> None:
    person = landlord()
    unit = add(person)
    for response in (
        person.post("/properties", {**FLAT, **change}),
        person.patch(f"/properties/{unit['id']}", change),
    ):
        assert code(response) == (422, "VALIDATION_ERROR")
        assert response.json()["details"]["fields"][0]["field"].startswith(next(iter(change)))
    assert person.get(f"/properties/{unit['id']}").json() == unit


def test_a_reference_is_unique_in_its_organization(landlord: LandlordMaker) -> None:
    person, neighbour = landlord(), landlord("Neighbour")
    add(person, reference="A1")
    other = add(person, reference="A2")
    add(neighbour, reference="A1")
    taken = (409, "REFERENCE_ALREADY_USED")
    assert code(person.post("/properties", {**FLAT, "reference": "A1 "})) == taken
    assert code(person.patch(f"/properties/{other['id']}", {"reference": "A1"})) == taken
    assert found(person) == ["A2", "A1"]


def test_changing_a_property(landlord: LandlordMaker, as_owner: Callable[..., Any]) -> None:
    person = landlord()
    unit = add(person, **FULL)
    path = f"/properties/{unit['id']}"
    changed = person.patch(path, {"notes": None, "areaM2": "150", "status": "VACANT"})
    assert changed.status_code == 200
    expected = {**FULL, "notes": None, "areaM2": "150.00", "status": "VACANT"}
    assert {name: changed.json()[name] for name in FULL} == expected
    log = "SELECT changes::text FROM app.audit_logs WHERE entity_id = $1 AND action = $2"
    assert '"to": "150"' in as_owner(log, UUID(unit["id"]), "PROPERTY_UPDATED")
    for cleared in ({"city": None}, {"type": None}, {"status": None}, {"parkingSpaces": None}):
        assert person.patch(path, cleared).status_code == 422


def test_filters_and_search(landlord: LandlordMaker) -> None:
    person = landlord()
    add(person, reference="A1", building="Cedar", ownerNameAr="رنا مثال")
    add(person, reference="A2", building="Cedar 100%", city="Jounieh", caza="KESERWAN")
    add(person, reference="B1", type="OFFICE", status="UNDER_RENOVATION", ownerName="Omar Example")
    assert found(person) == ["B1", "A2", "A1"]  # newest first
    assert found(person, building="Cedar") == ["A1"]
    assert found(person, caza="KESERWAN") == ["A2"]
    assert found(person, type="OFFICE", status="UNDER_RENOVATION") == ["B1"]
    assert found(person, type="OFFICE", status="VACANT") == []
    for words, expected in {
        "cedar": ["A2", "A1"],
        " a1 ": ["A1"],
        "joun": ["A2"],
        "omar": ["B1"],
        "رنا": ["A1"],
        "%": ["A2"],
        "_": [],
        "": ["B1", "A2", "A1"],
    }.items():
        assert found(person, q=words) == expected, words
    assert person.get("/properties", organizationId=str(uuid4())).status_code == 422


def test_every_type_can_be_chosen(landlord: LandlordMaker) -> None:
    person = landlord()
    for type in PropertyType:
        add(person, reference=type.value, type=type.value)
        assert found(person, type=type.value) == [type.value]


def test_pages(landlord: LandlordMaker) -> None:
    person = landlord()
    for number in range(5):
        add(person, reference=str(number))
    pages = [person.get("/properties", page=str(n), pageSize="2").json() for n in (1, 2, 3, 4)]
    assert [[unit["reference"] for unit in page["data"]] for page in pages] == [
        ["4", "3"],
        ["2", "1"],
        ["0"],
        [],
    ]
    assert pages[1]["meta"] == {"page": 2, "pageSize": 2, "total": 5}
    assert person.get("/properties").json()["meta"]["pageSize"] == 20
    for wrong in ({"page": "0"}, {"pageSize": "101"}, {"pageSize": "0"}):
        assert person.get("/properties", **wrong).status_code == 422


def test_the_current_lease(landlord: LandlordMaker, save: Save) -> None:
    """Today is 15 June 2026."""
    person = landlord()
    books = Books(person)
    current = books.lease("Karim Haddad")
    past_end = books.lease("Maya Khoury", start="2025-01-01", end="2025-12-31")
    future = books.lease("Later", start="2026-07-01", end="2027-06-30")
    draft = books.lease("Draft", status=LeaseStatus.DRAFT)
    save(*books.rows)

    def lease_of(property_id: UUID) -> Any:
        return person.get(f"/properties/{property_id}").json()["currentLease"]

    assert lease_of(current.property_id) == {
        "id": str(current.id),
        "tenantId": str(current.tenant_id),
        "tenantName": "Karim Haddad",
        "endDate": "2026-12-31",
    }
    assert lease_of(past_end.property_id)["tenantName"] == "Maya Khoury"
    assert lease_of(future.property_id) is None
    assert lease_of(draft.property_id) is None
    listed = person.get("/properties").json()
    assert listed["meta"]["total"] == 4
    assert sum(unit["currentLease"] is not None for unit in listed["data"]) == 2


def test_a_renewal_that_starts_today_shows_once(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    books = Books(person)
    old = books.lease("Karim Haddad", start="2025-06-15", end="2026-06-14")
    new = books.lease("Karim Haddad", start="2026-06-15", end="2027-06-14", renews=old)
    save(*books.rows)
    listed = person.get("/properties").json()
    assert (len(listed["data"]), listed["meta"]["total"]) == (1, 1)
    assert listed["data"][0]["currentLease"]["id"] == str(new.id)


def test_the_status_of_a_rented_property_comes_from_the_lease(
    landlord: LandlordMaker, save: Save
) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    save(*books.rows)
    path = f"/properties/{lease.property_id}"
    for status in ("VACANT", "UNDER_RENOVATION"):
        refused = person.patch(path, {"status": status, "city": "Beirut"})
        assert code(refused) == (409, "PROPERTY_HAS_ACTIVE_LEASE")
    assert person.patch(path, {"city": "Beirut"}).json()["city"] == "Beirut"
    assert person.get(path).json()["status"] == PropertyStatus.RENTED


def test_deleting_a_property(
    landlord: LandlordMaker, save: Save, as_owner: Callable[..., Any]
) -> None:
    person = landlord()
    unit = add(person)
    path = f"/properties/{unit['id']}"
    deleted = person.delete(path)
    assert (deleted.status_code, deleted.content) == (204, b"")
    assert code(person.get(path)) == code(person.delete(path)) == (404, "NOT_FOUND")
    log = "SELECT count(*) FROM app.audit_logs WHERE entity_id = $1 AND action = $2"
    assert as_owner(log, UUID(unit["id"]), "PROPERTY_DELETED") == 1

    books = Books(person)
    lease = books.lease("Karim Haddad", status=LeaseStatus.CANCELLED)
    spent = books.unit()
    books.add(
        Expense(
            organization_id=books.organization,
            property_id=spent.id,
            category=ExpenseCategory.REPAIR,
            borne_by=CostBearer.LANDLORD,
            amount=10,
            currency=Currency.USD,
            incurred_on=date(2026, 6, 15) - timedelta(days=1),
        )
    )
    save(*books.rows)
    for used in (lease.property_id, spent.id):
        assert code(person.delete(f"/properties/{used}")) == (409, "PROPERTY_IN_USE")
        assert person.get(f"/properties/{used}").status_code == 200


def test_building_names(landlord: LandlordMaker) -> None:
    person, neighbour = landlord(), landlord("Neighbour")
    for building in ("Hamra 12", "Cedar", "Cedar", None):
        add(person, building=building)
    add(neighbour, building="Secret Tower")
    assert person.get("/buildings").json() == ["Cedar", "Hamra 12"]
    assert person.get("/buildings", q="HAM").json() == ["Hamra 12"]


def groups(person: Person, **filters: str) -> list[str]:
    """ "Cedar 3" for a building with three units, "A1" for a property by itself."""
    return [
        f"{group['building']['name']} {group['building']['units']}"
        if group["building"]
        else group["property"]["reference"]
        for group in person.get("/property-groups", **filters).json()["data"]
    ]


def test_units_of_a_building_are_grouped(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    add(person, reference="A10", building="Cedar")
    add(person, reference="A2", building="Cedar", status="UNDER_RENOVATION")
    add(person, reference="A1", building="Cedar", type="OFFICE")
    add(person, reference="H1", building="Hamra 12")
    add(person, reference="J1", building="Cedar", city="Jounieh", caza="KESERWAN")
    add(person, reference="V1")
    add(person, reference="V2")
    assert groups(person) == ["V2", "V1", "J1", "H1", "Cedar 3"]  # another Cedar in Jounieh

    listed = person.get("/property-groups").json()
    assert listed["meta"]["total"] == 5
    assert listed["data"][-1] == {
        "building": {
            "name": "Cedar",
            "caza": "METN",
            "city": "Dbayeh",
            "units": 3,
            "rented": 0,
            "vacant": 2,
            "underRenovation": 1,
        },
        "property": None,
    }
    assert found(person, building="Cedar", city="Dbayeh", caza="METN") == ["A1", "A2", "A10"]

    assert groups(person, status="VACANT") == ["V2", "V1", "J1", "H1", "Cedar 2"]
    assert groups(person, type="OFFICE") == ["A1"]  # the only match, so the unit itself
    assert groups(person, q="cedar") == ["J1", "Cedar 3"]
    pages = [groups(person, page=str(n), pageSize="2") for n in (1, 2, 3)]
    assert pages == [["V2", "V1"], ["J1", "H1"], ["Cedar 3"]]


def test_the_highest_number_comes_first(landlord: LandlordMaker) -> None:
    person = landlord()
    for name in ("20 Hamra", "101", "Villa 500", "3B", "٤٥ جونية", "7" * 200):
        add(person, reference=name)
    assert found(person) == ["7" * 200, "101", "٤٥ جونية", "20 Hamra", "3B", "Villa 500"]
    assert groups(person) == found(person)

    for name in ("A10", "9", "A2", "10"):
        add(person, reference=name, building="50 Cedar")
    add(person, reference="60", building="1 Tower")  # its card shows its own code
    in_order = ["101", "60", "50 Cedar 4", "٤٥ جونية", "20 Hamra", "3B", "Villa 500"]
    assert groups(person)[1:] == in_order
    pages = [name for n in (1, 2, 3) for name in groups(person, page=str(n), pageSize="3")]
    assert pages[1:] == in_order
    assert found(person, building="50 Cedar") == ["10", "9", "A2", "A10"]


def test_a_single_property_in_the_groups_shows_its_lease(
    landlord: LandlordMaker, save: Save
) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    save(*books.rows)
    [group] = person.get("/property-groups").json()["data"]
    assert group["property"] == person.get(f"/properties/{lease.property_id}").json()
    assert group["property"]["currentLease"]["tenantName"] == "Karim Haddad"


def test_another_organization_reaches_nothing(landlord: LandlordMaker) -> None:
    owner, stranger = landlord(), landlord("Stranger")
    unit = add(owner, reference="A1")
    path = f"/properties/{unit['id']}"
    missing = (404, "NOT_FOUND")
    assert code(stranger.get(path)) == missing
    assert code(stranger.patch(path, {"city": "Stolen"})) == missing
    assert code(stranger.patch(path, {"status": "VACANT"})) == missing
    assert code(stranger.delete(path)) == missing
    assert stranger.get("/properties").json()["data"] == []
    assert stranger.get("/property-groups").json()["data"] == []
    assert owner.get(path).json() == unit
