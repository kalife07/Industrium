from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import event

from app.core.auth import Landlord
from app.core.database import Session
from app.models import Tenant, User
from app.models.enums import Role
from tests.db.conftest import Api, Person

LandlordMaker = Callable[..., Person]
SIGN_UP = {"name": "Cedar Rentals", "fullName": "Rana Example", "locale": "fr"}
LANDLORD_PATHS = [
    "/organizations/current",
    "/dashboard/summary",
    "/dashboard/income-by-month?currency=USD",
    "/dashboard/alerts",
    "/properties",
    f"/properties/{uuid4()}",
    "/buildings",
    "/property-groups",
    "/tenants",
    f"/tenants/{uuid4()}",
    "/leases",
    f"/leases/{uuid4()}",
    f"/leases/{uuid4()}/schedule-preview",
    f"/leases/{uuid4()}/rent-charges",
    "/payments",
    f"/payments/{uuid4()}",
    f"/payments/{uuid4()}/receipt",
    "/exchange-rates",
    "/exchange-rates/current",
    "/utilities",
    f"/utilities/{uuid4()}",
    "/documents?unlinked=true",
    f"/documents/{uuid4()}/download-url",
]


def test_health(api: Api) -> None:
    response = api.client.get("/api/v1/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_sign_up(api: Api, login: Callable[[], UUID], as_owner: Callable[..., Any]) -> None:
    person = api.as_user(login())
    before = person.get("/me")
    assert (before.status_code, before.json()["code"]) == (403, "ACCOUNT_SETUP_REQUIRED")

    created = person.post("/organizations", SIGN_UP)
    assert created.status_code == 201
    organization = created.json()
    assert organization["name"] == "Cedar Rentals"
    assert organization["aiReadingEnabled"] is False

    me = person.get("/me").json()
    assert me == {
        "id": str(person.user),
        "role": "LANDLORD",
        "fullName": "Rana Example",
        "email": f"{person.user}@example.test",
        "phone": None,
        "locale": "fr",
        "organization": {"id": organization["id"], "name": "Cedar Rentals", "status": "ACTIVE"},
    }

    again = person.post("/organizations", SIGN_UP)
    assert (again.status_code, again.json()["code"]) == (409, "ACCOUNT_ALREADY_EXISTS")
    log = "SELECT count(*) FROM app.audit_logs WHERE entity_id = $1 AND request_id = $2"
    created_by = created.headers["X-Request-ID"]
    assert as_owner(log, UUID(organization["id"]), created_by) == 1


@pytest.mark.parametrize(
    "change",
    [{"organizationId": str(uuid4())}, {"name": "  "}, {"phone": "70123456"}, {"locale": "de"}],
)
def test_sign_up_refuses(api: Api, login: Callable[[], UUID], change: dict[str, str]) -> None:
    response = api.as_user(login()).post("/organizations", {**SIGN_UP, **change})
    assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR")
    assert response.json()["details"]["fields"][0]["field"] == next(iter(change))


def test_changing_my_profile(landlord: LandlordMaker) -> None:
    person, neighbour = landlord(), landlord()
    changed = person.patch("/me", {"fullName": "New Name", "phone": "+96170123456"})
    assert changed.status_code == 200
    assert person.get("/me").json()["fullName"] == "New Name"
    assert person.patch("/me", {"phone": None}).json()["phone"] is None
    assert neighbour.get("/me").json()["fullName"] == "Rana Example"
    for refused in ({"role": "ADMIN"}, {"fullName": None}, {"locale": None}):
        assert person.patch("/me", refused).status_code == 422


def test_changing_the_organization(landlord: LandlordMaker, as_owner: Callable[..., Any]) -> None:
    person, neighbour = landlord(), landlord("Neighbour")
    changed = person.patch("/organizations/current", {"nameAr": "الأرز", "aiReadingEnabled": True})
    assert changed.status_code == 200
    now = person.get("/organizations/current").json()
    assert (now["nameAr"], now["aiReadingEnabled"], now["name"]) == ("الأرز", True, "Cedar Rentals")
    assert neighbour.get("/organizations/current").json()["nameAr"] is None
    assert person.patch("/organizations/current", {"status": "ACTIVE"}).status_code == 422

    changes = as_owner(
        "SELECT changes->'ai_reading_enabled' ->> 'to' FROM app.audit_logs"
        " WHERE entity_id = $1 AND action = 'ORGANIZATION_UPDATED'",
        UUID(now["id"]),
    )
    assert changes == "true"


def test_suspended_accounts(landlord: LandlordMaker, as_owner: Callable[..., Any]) -> None:
    person = landlord()
    organization = UUID(person.get("/me").json()["organization"]["id"])
    as_owner("UPDATE app.organizations SET status = 'SUSPENDED' WHERE id = $1", organization)
    assert person.get("/me").json()["organization"]["status"] == "SUSPENDED"
    for path in LANDLORD_PATHS:
        response = person.get(path)
        assert (response.status_code, response.json()["code"]) == (403, "ORGANIZATION_SUSPENDED")
    assert person.patch("/me", {"fullName": "x"}).json()["code"] == "ORGANIZATION_SUSPENDED"

    as_owner("UPDATE app.users SET status = 'SUSPENDED' WHERE id = $1", person.user)
    assert person.get("/me").json()["code"] == "ACCOUNT_SUSPENDED"


@pytest.mark.parametrize("role", [Role.TENANT, Role.ADMIN])
def test_other_roles_reach_no_landlord_endpoint(
    api: Api,
    login: Callable[[], UUID],
    landlord: LandlordMaker,
    save: Callable[..., None],
    role: Role,
) -> None:
    person = api.as_user(login())
    save(User(id=person.user, role=role, full_name="Other", email="other@example.test"))
    if role is Role.TENANT:
        organization = UUID(landlord().get("/me").json()["organization"]["id"])
        save(
            Tenant(
                organization_id=organization,
                user_id=person.user,
                full_name="Other",
                phone="+96170000000",
            )
        )
    assert person.get("/me").json()["organization"] is None
    for path in LANDLORD_PATHS:
        response = person.get(path)
        assert (response.status_code, response.json()["code"]) == (403, "ROLE_NOT_ALLOWED")
    assert person.patch("/organizations/current", {"name": "x"}).status_code == 403


def test_a_failed_commit_is_never_reported_as_a_success(
    app: FastAPI, landlord: LandlordMaker
) -> None:
    """The commit must happen before the response leaves, not after."""
    order: list[str] = []

    @app.post("/api/v1/test-commit")
    async def change(landlord: Landlord, session: Session) -> str:
        landlord.user.full_name = "Unsaved"

        def fail(*_: object) -> None:
            order.append("commit")
            raise RuntimeError("connection lost")

        event.listen(session.sync_session, "before_commit", fail)
        return "saved"

    person = landlord()
    assert person.post("/test-commit", {}).status_code == 500
    assert order == ["commit"]
    assert person.get("/me").json()["fullName"] == "Rana Example"


def test_an_error_undoes_the_whole_request(app: FastAPI, landlord: LandlordMaker) -> None:
    @app.post("/api/v1/test-error")
    async def change(landlord: Landlord, session: Session) -> None:
        landlord.user.full_name = "Unsaved"
        await session.flush()
        raise RuntimeError("after the write")

    person = landlord()
    assert person.post("/test-error", {}).status_code == 500
    assert person.get("/me").json()["fullName"] == "Rana Example"
