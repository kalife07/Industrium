"""Today is 15 June 2026 in these tests."""

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest

from tests.db.conftest import Person
from tests.db.test_properties_api import code

LandlordMaker = Callable[..., Person]


def set_rate(person: Person, rate: str, day: str | None = None, **more: object) -> dict[str, Any]:
    dated = {"effectiveDate": day} if day else {}
    response = person.post("/exchange-rates", {"rate": rate, "confirmRate": True, **dated, **more})
    assert response.status_code == 201, response.text
    saved: dict[str, Any] = response.json()
    return saved


def test_the_current_rate(landlord: LandlordMaker, as_owner: Callable[..., Any]) -> None:
    person = landlord()

    def current(**on: str) -> str:
        return str(person.get("/exchange-rates/current", **on).json()["rate"])

    assert code(person.get("/exchange-rates/current")) == (404, "EXCHANGE_RATE_NOT_SET")
    first = set_rate(person, "89500")
    assert (first["rate"], first["effectiveDate"]) == ("89500.0000", "2026-06-15")
    assert first["setByUserId"] == str(person.user)
    set_rate(person, "89000", "2026-06-01")
    assert current() == "89500.0000"
    assert current(on="2026-06-14") == "89000.0000"
    assert code(person.get("/exchange-rates/current", on="2026-05-31"))[0] == 404
    set_rate(person, "90000.25")  # a correction on the same day
    set_rate(person, "91000", "2026-07-01")  # known in advance
    assert current() == "90000.2500"
    assert current(on="2026-07-02") == "91000.0000"
    rates = person.get("/exchange-rates").json()["data"]
    days = [rate["effectiveDate"] for rate in rates]
    assert days == ["2026-07-01", "2026-06-15", "2026-06-15", "2026-06-01"]
    assert [rates[1]["rate"], rates[2]["rate"]] == ["90000.2500", "89500.0000"]
    dashboard = person.get("/dashboard/summary", **{"from": "2026-06-01", "to": "2026-06-30"})
    assert dashboard.json()["exchangeRate"]["rate"].startswith("90000.25")
    action = "SELECT action FROM app.audit_logs WHERE entity_id = $1"
    assert as_owner(action, UUID(first["id"])) == "EXCHANGE_RATE_SET"


@pytest.mark.parametrize("rate", ["0", "-1", "89,500", "1e5", "89500.00001", 89500, None])
def test_refused_rates(landlord: LandlordMaker, rate: object) -> None:
    person = landlord()
    assert code(person.post("/exchange-rates", {"rate": rate})) == (422, "VALIDATION_ERROR")
    assert person.get("/exchange-rates").json()["data"] == []


def test_a_slip_must_be_confirmed(landlord: LandlordMaker) -> None:
    """All other checks compare with this rate, so a wrong one would hide the next mistakes."""
    person = landlord()
    set_rate(person, "89500", confirmRate=False)  # nothing to compare the first one with
    refused = person.post("/exchange-rates", {"rate": "8950"})
    assert code(refused) == (409, "RATE_CONFIRMATION_REQUIRED")
    assert refused.json()["details"] == {"currentRate": "89500.0000"}
    set_rate(person, "8950", confirmRate=True)


def test_each_organization_has_its_own(landlord: LandlordMaker) -> None:
    person, other = landlord(), landlord("Other")
    set_rate(person, "89500")
    assert other.get("/exchange-rates").json()["data"] == []
    assert code(other.get("/exchange-rates/current"))[0] == 404
