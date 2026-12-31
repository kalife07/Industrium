import json
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest

from tests.db.conftest import AsWorld, Person
from tests.db.world import World

LandlordMaker = Callable[..., Person]
FLAT = {"type": "APARTMENT", "caza": "METN", "city": "Dbayeh"}
USD = {"amount": "45.50", "currency": "USD"}
LBP = {"amount": "2500000", "currency": "LBP"}
NOTHING = {"water": None, "electricity": None, "tax": None, "maintenance": None}


def new_property(person: Person, **details: object) -> str:
    created = person.post("/properties", {**FLAT, **details})
    assert created.status_code == 201
    id: str = created.json()["id"]
    return id


def boxes(person: Person, **filters: str) -> list[Any]:
    data: list[Any] = person.get("/utilities", **filters).json()["data"]
    return data


def test_a_new_property_has_one(landlord: LandlordMaker) -> None:
    person = landlord()
    assert boxes(person) == []
    unit = new_property(person, reference="A1", building="Cedar")
    [box] = boxes(person)
    assert (box["name"], box["property"]["id"], box["property"]["reference"]) == (None, unit, "A1")
    assert {name: box[name] for name in NOTHING} == NOTHING
    assert person.get(f"/utilities/{box['id']}").json() == box

    # It follows the property, and doesn't keep it from being deleted.
    person.patch(f"/properties/{unit}", {"reference": "A2"})
    person.patch(f"/utilities/{box['id']}", {"tax": USD})
    assert boxes(person)[0]["property"]["reference"] == "A2"
    refused = person.delete(f"/utilities/{box['id']}")
    assert (refused.status_code, refused.json()["code"]) == (409, "UTILITY_OF_A_PROPERTY")
    renamed = person.patch(f"/utilities/{box['id']}", {"name": "Mine"})
    assert renamed.json()["code"] == "UTILITY_OF_A_PROPERTY"
    assert person.delete(f"/properties/{unit}").status_code == 204
    assert boxes(person) == []


def test_amounts(landlord: LandlordMaker, as_owner: Callable[..., Any]) -> None:
    person = landlord()
    new_property(person)
    path = f"/utilities/{boxes(person)[0]['id']}"

    saved = person.patch(path, {"water": USD, "electricity": LBP}).json()
    assert saved["water"] == USD
    assert saved["electricity"] == {"amount": "2500000.00", "currency": "LBP"}
    assert (saved["tax"], saved["maintenance"]) == (None, None)

    # What isn't sent stays, a new amount replaces the old one, and null takes it away.
    new = {"amount": "50.00", "currency": "USD"}
    saved = person.patch(path, {"water": new, "electricity": None, "maintenance": USD}).json()
    assert (saved["water"], saved["electricity"], saved["maintenance"]) == (new, None, USD)
    saved = person.patch(path, {"tax": USD}).json()
    assert (saved["water"], saved["tax"], saved["maintenance"]) == (new, USD, USD)
    person.patch(path, {"tax": USD})  # nothing new, so nothing to log

    log = "SELECT array_agg(changes ORDER BY created_at) FROM app.audit_logs WHERE entity_id = $1"
    changes = [json.loads(change) for change in as_owner(log, UUID(saved["id"]))]
    assert len(changes) == 3
    assert changes[1]["water"] == {"from": USD, "to": new}


@pytest.mark.parametrize(
    ("bill", "field"),
    [
        ({"amount": "0", "currency": "USD"}, "water"),
        ({"amount": "-5", "currency": "USD"}, "water"),
        ({"amount": 45.5, "currency": "USD"}, "water"),
        ({"amount": "45.50"}, "water.currency"),
        ({"amount": "45.50", "currency": "EUR"}, "water.currency"),
        ({"amount": "1000.50", "currency": "LBP"}, "water.amount"),
    ],
)
def test_refused_amounts(landlord: LandlordMaker, bill: dict[str, object], field: str) -> None:
    person = landlord()
    new_property(person)
    path = f"/utilities/{boxes(person)[0]['id']}"
    refused = person.patch(path, {"water": bill})
    assert (refused.status_code, refused.json()["code"]) == (422, "VALIDATION_ERROR")
    assert refused.json()["details"]["fields"][0]["field"].startswith(field)
    assert person.get(path).json()["water"] is None


def test_one_added_by_hand(landlord: LandlordMaker) -> None:
    person = landlord()
    created = person.post("/utilities", {"name": " Grandmother's house "})
    assert created.status_code == 201
    box = created.json()
    assert (box["name"], box["property"]) == ("Grandmother's house", None)
    path = f"/utilities/{box['id']}"
    changed = person.patch(path, {"name": "Village house", "water": LBP}).json()
    assert (changed["name"], changed["water"]["amount"]) == ("Village house", "2500000.00")

    # It exists only here.
    assert person.get("/properties").json()["data"] == []
    units = person.get("/dashboard/summary", **{"from": "2026-06-01", "to": "2026-06-30"}).json()
    assert units["occupancy"]["rate"] is None

    for name in ("", " ", None, "x" * 201):
        assert person.post("/utilities", {"name": name}).status_code == 422
        assert person.patch(path, {"name": name}).status_code == 422
    assert person.delete(path).status_code == 204
    assert person.get(path).status_code == 404


def test_order_pages_and_search(landlord: LandlordMaker) -> None:
    person = landlord()
    for reference in ("3 Cedar", "101 Pine", "Villa"):
        new_property(person, reference=reference)
    new_property(person, building="Marina", city="Jounieh")
    person.post("/utilities", {"name": "20 Old shop"})

    def names(**filters: str) -> list[str | None]:
        return [
            box["name"] or box["property"]["reference"] or box["property"]["building"]
            for box in boxes(person, **filters)
        ]

    assert names() == ["101 Pine", "20 Old shop", "3 Cedar", "Marina", "Villa"]
    assert names(pageSize="2", page="2") == ["3 Cedar", "Marina"]
    assert names(q="old") == ["20 Old shop"]
    assert names(q="jounieh") == ["Marina"]
    assert names(q="%") == []


def test_another_organization_reaches_nothing(landlord: LandlordMaker) -> None:
    owner, stranger = landlord(), landlord("Pine Homes")
    new_property(owner)
    owner.post("/utilities", {"name": "Village house"})
    for box in boxes(owner):
        path = f"/utilities/{box['id']}"
        assert stranger.get(path).status_code == 404
        assert stranger.patch(path, {"water": USD}).status_code == 404
        assert stranger.delete(path).status_code == 404
        assert owner.get(path).json() == box
    assert boxes(stranger) == []


def test_what_the_database_refuses(world: AsWorld) -> None:
    async def rule(w: World) -> None:
        db = w.db
        add = "INSERT INTO app.utility_accounts (organization_id, {0}) VALUES ($1, {1})"
        await db.refused("property_or_name", add.format("water_amount", "NULL"), w.a)
        await db.refused("water_complete", add.format("name, water_amount", "'x', 5"), w.a)
        lbp = add.format("name, tax_amount, tax_currency", "'x', 5.5, 'LBP'")
        await db.refused("tax_lbp_whole", lbp, w.a)
        await db.refused("row-level security", add.format("name", "'x'"), w.b)
        second = "INSERT INTO app.utility_accounts (organization_id, property_id) VALUES ($1, $2)"
        await db.refused("property_id_key", second, w.a, w.flat)
        remove = "DELETE FROM app.utility_accounts WHERE property_id = $1"
        assert await db.run(remove, w.flat) == 0
        move = "UPDATE app.utility_accounts SET property_id = NULL"
        await db.refused("permission denied", move)

    world(rule)
