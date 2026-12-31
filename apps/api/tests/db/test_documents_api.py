from collections.abc import Callable
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.models import Document, Ticket
from app.models.enums import DocumentStatus, DocumentType, TicketCategory
from tests.db.conftest import Person
from tests.db.fake_storage import FakeStorage
from tests.db.test_dashboard_api import Books
from tests.db.test_properties_api import add, code
from tests.images import PDF, SECRET, picture

LandlordMaker = Callable[..., Person]
Save = Callable[..., None]
AsOwner = Callable[..., Any]
FILE = {"fileName": "deed.pdf", "mimeType": "application/pdf", "sizeBytes": len(PDF)}
PHOTO = {"fileName": "front.jpg", "mimeType": "image/jpeg", "sizeBytes": 1000}
HASH = "0" * 64


def start(person: Person, **fields: object) -> Any:
    return person.post("/documents/upload-url", {**FILE, **fields})


def upload(person: Person, storage: FakeStorage, content: bytes = PDF, **fields: object) -> Any:
    started = start(person, **fields)
    assert started.status_code == 201, started.text
    storage.receive(started.json()["uploadUrl"], content)
    return person.post(f"/documents/{started.json()['documentId']}/complete", {})


def test_a_title_deed(landlord: LandlordMaker, storage: FakeStorage, as_owner: AsOwner) -> None:
    person = landlord()
    unit = add(person)["id"]
    done = upload(person, storage, type="TITLE_DEED", propertyId=unit)
    assert done.status_code == 200
    document = done.json()
    assert document | {"id": "", "createdAt": ""} == {
        "id": "",
        "type": "TITLE_DEED",
        "status": "AVAILABLE",
        "fileName": "deed.pdf",
        "mimeType": "application/pdf",
        "sizeBytes": len(PDF),
        "propertyId": unit,
        "tenantId": None,
        "leaseId": None,
        "paymentId": None,
        "expenseId": None,
        "ticketId": None,
        "url": None,  # opened with its own short link
        "createdAt": "",
    }
    [path] = storage.files  # the quarantined copy is gone
    assert path.endswith(f"/{document['id']}.pdf")
    assert not path.startswith("quarantine")

    listed = person.get("/documents", propertyId=unit).json()
    assert (listed["data"], listed["meta"]["total"]) == ([document], 1)
    link = person.get(f"/documents/{document['id']}/download-url")
    assert link.json()["url"] == f"http://storage.test/{path}"
    assert storage.lasting[-1] == timedelta(minutes=5)
    views = "SELECT count(*) FROM app.audit_logs WHERE action = 'ID_DOCUMENT_VIEWED'"
    assert as_owner(views + " AND entity_id = $1", UUID(document["id"])) == 0

    again = person.post(f"/documents/{document['id']}/complete", {})
    assert code(again) == (409, "DOCUMENT_NOT_PENDING")

    assert person.delete(f"/documents/{document['id']}").status_code == 204
    assert storage.files == {}
    assert person.get("/documents", propertyId=unit).json()["data"] == []
    log = "SELECT count(*) FROM app.audit_logs WHERE action = 'DOCUMENT_DELETED' AND entity_id = $1"
    assert as_owner(log, UUID(document["id"])) == 1


def test_a_photo_loses_its_location_and_can_be_shown(
    landlord: LandlordMaker, storage: FakeStorage
) -> None:
    person = landlord()
    unit = add(person)["id"]
    photo = {**PHOTO, "type": "PROPERTY_PHOTO", "propertyId": unit}
    done = upload(person, storage, picture(), **photo).json()
    [(path, (content, mime_type))] = storage.files.items()
    assert SECRET.encode() not in content
    assert mime_type == "image/jpeg"
    assert done["sizeBytes"] == len(content)
    assert done["url"] == f"http://storage.test/{path}"
    [listed] = person.get("/documents", propertyId=unit, type="PROPERTY_PHOTO").json()["data"]
    assert listed["url"] == done["url"]
    assert person.get("/documents", propertyId=unit, type="TITLE_DEED").json()["data"] == []


def test_a_map_of_a_property(landlord: LandlordMaker, storage: FakeStorage) -> None:
    person = landlord()
    unit = add(person)["id"]
    about = {"type": "PROPERTY_MAP", "propertyId": unit, "sizeBytes": 1000, "fileName": "map.png"}
    done = upload(person, storage, picture("PNG"), **about, mimeType="image/png").json()
    [(path, (content, _))] = storage.files.items()
    assert SECRET.encode() not in content
    assert done["url"] == f"http://storage.test/{path}"
    assert person.get("/documents", propertyId=unit, type="PROPERTY_MAP").json()["data"] == [done]
    assert person.get("/documents", propertyId=unit, type="PROPERTY_PHOTO").json()["data"] == []

    for other in ("image/webp", "application/pdf"):
        assert code(start(person, **about, mimeType=other)) == (422, "FILE_TYPE_NOT_ALLOWED")
    disguised = upload(person, storage, picture("WEBP"), **about, mimeType="image/png")
    assert code(disguised) == (422, "FILE_REJECTED")
    assert disguised.json()["details"] == {"reason": "WRONG_TYPE"}
    lost = {**about, "propertyId": None, "tenantId": str(uuid4()), "mimeType": "image/png"}
    assert code(start(person, **lost)) == (422, "DOCUMENT_PARENT_INVALID")
    assert code(person.delete(f"/properties/{unit}")) == (409, "PROPERTY_IN_USE")


def test_the_real_type_counts(landlord: LandlordMaker, storage: FakeStorage) -> None:
    person = landlord()
    unit = add(person)["id"]
    done = upload(person, storage, picture("PNG"), type="TITLE_DEED", propertyId=unit)
    assert done.json()["mimeType"] == "image/png"  # announced as a PDF


def test_a_rejected_file(landlord: LandlordMaker, storage: FakeStorage, as_owner: AsOwner) -> None:
    person = landlord()
    unit = add(person)["id"]
    refused = upload(person, storage, b"<script>", type="TITLE_DEED", propertyId=unit)
    assert code(refused) == (422, "FILE_REJECTED")
    assert refused.json()["details"] == {"reason": "WRONG_TYPE"}
    assert storage.files == {}
    status = "SELECT status FROM app.documents WHERE property_id = $1"
    assert as_owner(status, UUID(unit)) == "REJECTED"  # kept although the request failed
    assert person.get("/documents", propertyId=unit).json()["data"] == []
    assert person.delete(f"/properties/{unit}").status_code == 204  # nothing useful is linked


def test_finishing_without_a_file(landlord: LandlordMaker, storage: FakeStorage) -> None:
    person = landlord()
    unit = add(person)["id"]
    started = start(person, type="TITLE_DEED", propertyId=unit).json()
    path = f"/documents/{started['documentId']}"
    assert code(person.post(f"{path}/complete", {})) == (422, "FILE_MISSING")
    assert code(person.get(f"{path}/download-url")) == (409, "DOCUMENT_NOT_AVAILABLE")
    storage.receive(started["uploadUrl"], PDF)  # the slow upload arrives after all
    assert person.post(f"{path}/complete", {}).status_code == 200


def test_a_property_with_documents_is_not_deleted(
    landlord: LandlordMaker, storage: FakeStorage
) -> None:
    person = landlord()
    unit = add(person)["id"]
    document = upload(person, storage, type="TITLE_DEED", propertyId=unit).json()
    unfinished = start(person, type="TITLE_DEED", propertyId=unit).json()
    storage.receive(unfinished["uploadUrl"], PDF)
    assert code(person.delete(f"/properties/{unit}")) == (409, "PROPERTY_IN_USE")
    assert len(storage.files) == 2  # a refused deletion removes nothing

    person.delete(f"/documents/{document['id']}")
    assert person.delete(f"/properties/{unit}").status_code == 204
    assert storage.files == {}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"type": "RECEIPT"}, "DOCUMENT_TYPE_NOT_UPLOADABLE"),
        ({"type": "LEASE_CONTRACT"}, "DOCUMENT_TYPE_NOT_UPLOADABLE"),
        ({"mimeType": "image/gif"}, "FILE_TYPE_NOT_ALLOWED"),
        ({"type": "PROPERTY_PHOTO"}, "FILE_TYPE_NOT_ALLOWED"),  # it is a PDF
        ({"sizeBytes": 20 * 1024 * 1024 + 1}, "FILE_TOO_LARGE"),
        ({"type": "ID_CARD"}, "DOCUMENT_PARENT_INVALID"),
        ({"propertyId": None}, "DOCUMENT_PARENT_INVALID"),
        ({"tenantId": str(uuid4())}, "DOCUMENT_PARENT_INVALID"),
        ({"type": "OTHER", "propertyId": None}, "DOCUMENT_PARENT_INVALID"),
        ({"type": "INVOICE"}, "DOCUMENT_PARENT_INVALID"),
        ({"sizeBytes": 0}, "VALIDATION_ERROR"),
        ({"fileName": " "}, "VALIDATION_ERROR"),
        ({"storagePath": "x"}, "VALIDATION_ERROR"),
    ],
)
def test_refused_uploads(landlord: LandlordMaker, change: dict[str, object], expected: str) -> None:
    person = landlord()
    body = {"type": "TITLE_DEED", "propertyId": add(person)["id"]}
    assert code(start(person, **(body | change))) == (422, expected)


def test_file_names_are_only_text(landlord: LandlordMaker, storage: FakeStorage) -> None:
    person = landlord()
    unit = add(person)["id"]
    names = {
        "../../etc/passwd": "passwd",
        "C:\\deeds\\سند.pdf": "سند.pdf",
        "a\u202egpj.pdf": "agpj.pdf",  # an invisible letter that reverses the rest
        "\u200f": "file",
    }
    for sent, kept in names.items():
        done = upload(person, storage, type="TITLE_DEED", propertyId=unit, fileName=sent)
        assert done.json()["fileName"] == kept


def test_every_look_at_an_identity_document_is_logged(
    landlord: LandlordMaker, storage: FakeStorage, save: Save, as_owner: AsOwner
) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    save(*books.rows)
    done = upload(person, storage, type="PASSPORT", tenantId=str(lease.tenant_id)).json()
    assert done["url"] is None
    for _ in range(2):
        assert person.get(f"/documents/{done['id']}/download-url").status_code == 200
    log = "SELECT count(*) FROM app.audit_logs WHERE action = $1 AND entity_id = $2"
    assert as_owner(log, "ID_DOCUMENT_VIEWED", UUID(done["id"])) == 2


def test_bills_can_wait_for_their_expense(landlord: LandlordMaker, storage: FakeStorage) -> None:
    person = landlord()
    bill = upload(person, storage, type="INVOICE").json()
    assert person.get("/documents", unlinked="true").json()["data"] == [bill]


def test_listing_needs_exactly_one_parent(landlord: LandlordMaker) -> None:
    person = landlord()
    one = str(uuid4())
    for wrong in ({}, {"propertyId": one, "tenantId": one}, {"propertyId": one, "unlinked": "1"}):
        assert code(person.get("/documents", **wrong)) == (422, "VALIDATION_ERROR")


def test_a_ticket_has_at_most_ten_photos(landlord: LandlordMaker, save: Save) -> None:
    person = landlord()
    books = Books(person)
    unit = books.unit()
    ticket = books.add(
        Ticket(
            id=uuid4(),
            organization_id=books.organization,
            property_id=unit.id,
            opened_by_user_id=books.user,
            category=TicketCategory.PLUMBING,
            title="Leak",
        )
    )

    def photo(status: DocumentStatus) -> None:
        books.add(
            Document(
                organization_id=books.organization,
                type=DocumentType.TICKET_PHOTO,
                status=status,
                ticket_id=ticket.id,
                storage_path=str(uuid4()),
                file_name="leak.jpg",
                mime_type="image/jpeg",
                size_bytes=1,
                sha256=HASH,
                uploaded_by_user_id=books.user,
            )
        )

    photo(DocumentStatus.REJECTED)
    for _ in range(9):
        photo(DocumentStatus.AVAILABLE)
    save(*books.rows)
    body = {**PHOTO, "type": "TICKET_PHOTO", "ticketId": str(ticket.id)}
    assert start(person, **body).status_code == 201
    assert code(start(person, **body)) == (422, "TOO_MANY_PHOTOS")


def test_generated_documents_stay(
    landlord: LandlordMaker, storage: FakeStorage, save: Save
) -> None:
    person = landlord()
    books = Books(person)
    lease = books.lease("Karim Haddad")
    contract = books.add(
        Document(
            id=uuid4(),
            organization_id=books.organization,
            type=DocumentType.LEASE_CONTRACT,
            status=DocumentStatus.AVAILABLE,
            lease_id=lease.id,
            storage_path="contract",
            file_name="contract.pdf",
            mime_type="application/pdf",
            size_bytes=1,
            sha256=HASH,
            uploaded_by_user_id=books.user,
        )
    )
    save(*books.rows)
    path = f"/documents/{contract.id}"
    assert code(person.delete(path)) == (409, "DOCUMENT_NOT_DELETABLE")
    assert code(person.get(f"{path}/download-url")) == (409, "DOCUMENT_NOT_AVAILABLE")  # no file


def test_another_organization_reaches_no_document(
    landlord: LandlordMaker, storage: FakeStorage
) -> None:
    owner, stranger = landlord(), landlord("Stranger")
    unit = add(owner)["id"]
    document = upload(owner, storage, type="TITLE_DEED", propertyId=unit).json()
    pending = start(owner, type="TITLE_DEED", propertyId=unit).json()
    missing = (404, "NOT_FOUND")
    path = f"/documents/{document['id']}"
    assert code(stranger.get(f"{path}/download-url")) == missing
    assert code(stranger.delete(path)) == missing
    assert code(stranger.post(f"/documents/{pending['documentId']}/complete", {})) == missing
    assert code(start(stranger, type="TITLE_DEED", propertyId=unit)) == missing
    assert stranger.get("/documents", propertyId=unit).json()["data"] == []
    assert owner.get(f"{path}/download-url").status_code == 200
