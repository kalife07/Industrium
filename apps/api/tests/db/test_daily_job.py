from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.jobs import daily
from app.models import Document
from app.models.enums import DocumentStatus, DocumentType, PropertyStatus
from app.modules.leases.occupancy import sync_property_status
from tests.db.conftest import Database, Person
from tests.db.fake_storage import FakeStorage
from tests.db.test_dashboard_api import Books
from tests.db.test_leases_api import SIGNED, act, active, done, property_status, read

LandlordMaker = Callable[..., Person]
AsOwner = Callable[..., Any]
RunJob = Callable[[str], int]


@pytest.fixture
def job(loop: Any, database: Database, storage: FakeStorage) -> RunJob:
    """Runs it as the API's own role, for the given day."""

    async def go(day: date) -> int:
        engine = create_async_engine(database.api_url, poolclass=NullPool)
        try:
            return await daily.run(engine, storage, day)
        finally:
            await engine.dispose()

    return lambda day: int(loop.run(go(date.fromisoformat(day))))


def test_a_renewal_takes_over_on_its_first_day(
    landlord: LandlordMaker, job: RunJob, as_owner: AsOwner
) -> None:
    person, other = landlord(), landlord("Other")
    pairs = []
    for someone in (person, other):
        old = active(someone)
        new = done(act(someone, old, "renew", endDate="2028-05-31", rentAmount="500.00"))
        pairs.append((someone, old, done(act(someone, new, "activate", **SIGNED))))
    assert job("2027-05-31") == 0
    assert [read(someone, old)["status"] for someone, old, _ in pairs] == ["ACTIVE"] * 2
    assert job("2027-06-01") == 0
    assert job("2027-06-01") == 0  # running it again changes nothing
    for someone, old, new in pairs:
        assert read(someone, old)["status"] == "ENDED"
        assert read(someone, new)["status"] == "ACTIVE"
        assert property_status(someone, new) == "RENTED"
        log = "SELECT count(*) FROM app.audit_logs WHERE action = 'LEASE_ENDED' AND entity_id = $1"
        assert as_owner(log + " AND actor_user_id IS NULL", UUID(old["id"])) == 1
    # Cancelling it still opens the old one again.
    done(act(person, pairs[0][2], "cancel", reason="Changed their mind"))
    assert read(person, pairs[0][1])["status"] == "ACTIVE"


def test_a_property_is_rented_from_the_first_day(landlord: LandlordMaker, job: RunJob) -> None:
    person = landlord()
    lease = active(person, startDate="2026-07-01", endDate="2027-06-30")
    job("2026-06-30")
    assert property_status(person, lease) == "VACANT"
    job("2026-07-01")
    assert property_status(person, lease) == "RENTED"
    job("2028-01-01")  # nobody has ended it, so the tenant may still be there
    assert property_status(person, lease) == "RENTED"
    assert read(person, lease)["status"] == "ACTIVE"


def test_a_renovation_goes_on(
    landlord: LandlordMaker, job: RunJob, save: Callable[..., None]
) -> None:
    person = landlord()
    books = Books(person)
    renovated = books.unit(PropertyStatus.UNDER_RENOVATION)
    wrong = books.unit(PropertyStatus.RENTED)
    save(*books.rows)
    job("2026-06-15")
    states = [property_status(person, {"propertyId": unit.id}) for unit in (renovated, wrong)]
    assert states == ["UNDER_RENOVATION", "VACANT"]


def test_unfinished_uploads_are_deleted_after_a_day(
    landlord: LandlordMaker,
    job: RunJob,
    storage: FakeStorage,
    save: Callable[..., None],
    as_owner: AsOwner,
) -> None:
    books = Books(landlord())
    unit = books.unit()
    now = datetime.now(UTC)
    kept = []
    for status, age in (
        (DocumentStatus.PENDING, 25),
        (DocumentStatus.REJECTED, 25),
        (DocumentStatus.PENDING, 23),
        (DocumentStatus.AVAILABLE, 1000),
    ):
        file = books.add(
            Document(
                id=uuid4(),
                organization_id=books.organization,
                type=DocumentType.TITLE_DEED,
                status=status,
                property_id=unit.id,
                storage_path=str(uuid4()),
                file_name="deed.pdf",
                mime_type="application/pdf",
                size_bytes=4,
                sha256="0" * 64,
                uploaded_by_user_id=books.user,
                created_at=now - timedelta(hours=age),
            )
        )
        storage.files[file.storage_path] = (b"%PDF", "application/pdf")
        if status is DocumentStatus.AVAILABLE or age < 24:
            kept.append(file)
    save(*books.rows)
    assert job("2026-06-15") == 0
    assert storage.files.keys() == {file.storage_path for file in kept}
    count = "SELECT count(*) FROM app.documents WHERE property_id = $1"
    assert as_owner(count, unit.id) == len(kept)


def test_one_failure_does_not_stop_the_others(
    landlord: LandlordMaker, job: RunJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken, fine = landlord(), landlord("Fine")
    broken_id = Books(broken).organization
    leases = [active(p, startDate="2026-07-01", endDate="2027-06-30") for p in (broken, fine)]

    async def sometimes(session: Any, organization_id: UUID, day: date) -> None:
        if organization_id == broken_id:
            raise RuntimeError("broken")
        await sync_property_status(session, organization_id, day)

    monkeypatch.setattr(daily, "sync_property_status", sometimes)
    assert job("2026-07-01") == 1
    assert property_status(broken, leases[0]) == "VACANT"
    assert property_status(fine, leases[1]) == "RENTED"
