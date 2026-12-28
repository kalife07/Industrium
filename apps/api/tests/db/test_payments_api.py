"""Today is 15 June 2026 in these tests."""

from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.pdf.markup import Html
from tests.db.conftest import FakePrinter, Person
from tests.db.fake_storage import FakeStorage
from tests.db.test_exchange_rates_api import set_rate
from tests.db.test_leases_api import (
    ACTIONS,
    WHY,
    act,
    active,
    charges,
    done,
    draft,
    field_error,
    read,
)
from tests.db.test_properties_api import code

LandlordMaker = Callable[..., Person]
AsOwner = Callable[..., Any]
CASH = {"method": "CASH", "receivedOn": "2026-06-15"}
IN_LBP = {"currency": "LBP", "exchangeRate": "89500"}


def body(lease: dict[str, Any], amount: str, **more: object) -> dict[str, object]:
    return {"leaseId": lease["id"], "amount": amount, "currency": "USD", **CASH, **more}


def send(person: Person, data: dict[str, object], key: str | None = None) -> Any:
    return person.post("/payments", data, **{"Idempotency-Key": key or str(uuid4())})


def pay(person: Person, lease: dict[str, Any], amount: str, **more: object) -> dict[str, Any]:
    response = send(person, body(lease, amount, **more))
    assert response.status_code == 201, response.text
    payment: dict[str, Any] = response.json()
    return payment


def paid(payment: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [
        (one["periodStart"], one["amountInChargeCurrency"], one["amountInPaymentCurrency"])
        for one in payment["allocations"]
    ]


def owed(person: Person, lease: dict[str, Any], count: int = 3) -> list[tuple[str, str]]:
    return [
        (row["paymentStatus"], row["outstandingAmount"]) for row in charges(person, lease)[:count]
    ]


def balance(person: Person, lease: dict[str, Any], currency: str = "USD") -> tuple[str, str]:
    found = person.get(f"/tenants/{lease['tenantId']}").json()["balances"]
    [one] = [row for row in found if row["currency"] == currency]
    return one["outstanding"], one["credit"]


# ---- recording ----


def test_a_payment(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    lease = active(person)
    assert lease["hasPayments"] is False
    payment = pay(person, lease, "700", reference="  A-17 ")
    assert payment["receiptNumber"] == 1
    assert (payment["amount"], payment["currency"]) == ("700.00", "USD")
    assert (payment["exchangeRate"], payment["reference"]) == (None, "A-17")
    assert payment["tenant"] == {"id": lease["tenantId"], "fullName": "Karim Haddad"}
    assert payment["lease"] == {"id": lease["id"], "property": lease["property"]}
    assert paid(payment) == [
        ("2026-06-01", "500.00", "500.00"),
        ("2026-07-01", "200.00", "200.00"),
    ]
    assert payment["creditAmount"] == "0.00"
    assert owed(person, lease) == [("PAID", "0.00"), ("PARTIAL", "300.00"), ("UNPAID", "500.00")]
    assert balance(person, lease) == ("0.00", "0.00")
    assert read(person, lease)["hasPayments"] is True
    assert person.get(f"/payments/{payment['id']}").json() == payment
    assert person.get("/payments").json()["data"] == [payment]
    assert as_owner(ACTIONS, UUID(payment["id"])) == "PAYMENT_RECORDED"
    assert pay(person, lease, "1.00")["receiptNumber"] == 2


def test_lbp_for_rent_in_usd(landlord: LandlordMaker) -> None:
    """The example of docs/api.md."""
    person = landlord()
    lease = active(person)
    payment = pay(person, lease, "50000000", **IN_LBP)
    assert (payment["amount"], payment["exchangeRate"]) == ("50000000.00", "89500.0000")
    assert paid(payment) == [
        ("2026-06-01", "500.00", "44750000.00"),
        ("2026-07-01", "58.66", "5250000.00"),
    ]
    assert {one["exchangeRate"] for one in payment["allocations"]} == {"89500.0000"}
    # A new rate changes nothing that was already recorded.
    set_rate(person, "95000")
    assert person.get(f"/payments/{payment['id']}").json() == payment


def test_usd_for_rent_in_lbp(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person, rentAmount="45000000.00", currency="LBP")
    data = body(lease, "502.79")
    assert code(send(person, data)) == (422, "EXCHANGE_RATE_REQUIRED")
    payment = done(send(person, {**data, "exchangeRate": "89500"}))
    assert paid(payment) == [("2026-06-01", "45000000.00", "502.79")]


def test_lbp_for_rent_in_lbp_still_needs_a_rate(landlord: LandlordMaker) -> None:
    """The combined USD total on the dashboard uses it."""
    person = landlord()
    lease = active(person, rentAmount="45000000.00", currency="LBP")
    data = body(lease, "45000000", currency="LBP")
    assert code(send(person, data)) == (422, "EXCHANGE_RATE_REQUIRED")
    payment = done(send(person, {**data, **IN_LBP}))
    assert payment["exchangeRate"] == "89500.0000"
    assert payment["allocations"][0]["exchangeRate"] is None


def test_more_than_the_whole_rent(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person, endDate="2026-07-31")
    payment = pay(person, lease, "1100")
    assert len(payment["allocations"]) == 2
    assert payment["creditAmount"] == "100.00"
    assert balance(person, lease) == ("0.00", "100.00")
    assert pay(person, lease, "50")["allocations"] == []


def test_choosing_what_is_paid(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person)
    june, july, august, *_ = [row["id"] for row in charges(person, lease)]
    payment = pay(person, lease, "1200", rentChargeIds=[august, june])
    assert [one["rentChargeId"] for one in payment["allocations"]] == [june, august]
    assert payment["creditAmount"] == "200.00"  # July wasn't chosen
    assert owed(person, lease) == [("PAID", "0.00"), ("UNPAID", "500.00"), ("PAID", "0.00")]

    stranger = active(person)
    theirs = charges(person, stranger)[0]["id"]
    for wrong in (june, theirs, str(uuid4())):
        refused = send(person, body(lease, "10", rentChargeIds=[july, wrong]))
        assert code(refused) == (409, "CHARGE_NOT_PAYABLE")
        assert refused.json()["details"] == {"rentChargeId": wrong}
    twice = send(person, body(lease, "10", rentChargeIds=[july, july]))
    assert field_error(twice) == ("rentChargeIds", "VALUE_ERROR")


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"amount": "0"}, ("amount", "GREATER_THAN")),
        ({"amount": 500}, ("amount", "VALUE_ERROR")),
        ({"amount": "10.50", **IN_LBP}, ("amount", "LBP_WITH_DECIMALS")),
        ({"currency": "EUR"}, ("currency", "ENUM")),
        ({"method": "CARD"}, ("method", "ENUM")),
        ({"receivedOn": "2026-06-16"}, ("receivedOn", "IN_FUTURE")),
        ({"receivedOn": "0226-06-15"}, ("receivedOn", "GREATER_THAN_EQUAL")),
        ({"exchangeRate": "0"}, ("exchangeRate", "GREATER_THAN")),
        ({"exchangeRate": "89500.00001"}, ("exchangeRate", "VALUE_ERROR")),
        ({"rentChargeIds": []}, ("rentChargeIds", "TOO_SHORT")),
        ({"tenantId": str(uuid4())}, ("tenantId", "EXTRA_FORBIDDEN")),
        ({"receiptNumber": 7}, ("receiptNumber", "EXTRA_FORBIDDEN")),
    ],
)
def test_refused_payments(
    landlord: LandlordMaker, change: dict[str, object], error: tuple[str, str]
) -> None:
    person = landlord()
    lease = active(person)
    data = body(lease, "500") | change
    assert field_error(send(person, data)) == error
    assert field_error(person.post("/payments/preview", data)) == error
    # A refused payment takes no receipt number.
    assert pay(person, lease, "500")["receiptNumber"] == 1


def test_which_leases_can_be_paid(landlord: LandlordMaker) -> None:
    person = landlord()
    new, given_up = draft(person), active(person)
    done(act(person, given_up, "cancel", **WHY))
    for lease in (new, given_up):
        assert code(send(person, body(lease, "500"))) == (409, "LEASE_NOT_PAYABLE")
    left = active(person)
    leave = {"terminatedOn": "2026-06-10", "reason": "Left", "confirmProtectedPeriod": True}
    done(act(person, left, "terminate", **leave))
    assert paid(pay(person, left, "500")) == [("2026-06-01", "500.00", "500.00")]


def test_an_unusual_rate_must_be_confirmed(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person)
    assert done(send(person, body(lease, "8950", **IN_LBP | {"exchangeRate": "8950"})))
    set_rate(person, "89500", "2026-06-01")
    slip = body(lease, "8950000", **IN_LBP | {"exchangeRate": "8950"})
    refused = send(person, slip)
    assert code(refused) == (409, "RATE_CONFIRMATION_REQUIRED")
    assert refused.json()["details"] == {"currentRate": "89500.0000"}
    assert code(person.post("/payments/preview", slip)) == (409, "RATE_CONFIRMATION_REQUIRED")
    assert done(send(person, {**slip, "confirmRate": True}))["exchangeRate"] == "8950.0000"
    for near in ("71600", "107400"):  # exactly 20% away
        done(send(person, body(lease, "1000", **IN_LBP | {"exchangeRate": near})))
    # The rate of the day it was received counts, not today's.
    set_rate(person, "120000", "2026-06-10")
    old = body(lease, "1000", **IN_LBP) | {"receivedOn": "2026-06-05"}
    done(send(person, old))
    assert code(send(person, {**old, "receivedOn": "2026-06-12"}))[1] == (
        "RATE_CONFIRMATION_REQUIRED"
    )


def test_a_preview_saves_nothing(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person)
    data = body(lease, "50000000", **IN_LBP)
    preview = done(person.post("/payments/preview", data))
    assert [one["stillOwed"] for one in preview["allocations"]] == ["0.00", "441.34"]
    assert person.get("/payments").json()["data"] == []
    assert owed(person, lease, 1) == [("UNPAID", "500.00")]
    payment = done(send(person, data))
    assert paid(payment) == paid(preview)
    assert payment["creditAmount"] == preview["creditAmount"]


# ---- sent twice, and many at once ----


def test_the_same_payment_sent_twice(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person)
    data, key = body(lease, "500"), str(uuid4())
    assert code(person.post("/payments", data)) == (422, "IDEMPOTENCY_KEY_REQUIRED")
    assert code(send(person, data, "not-a-key")) == (422, "VALIDATION_ERROR")
    first = send(person, data, key)
    again = send(person, {**data, "amount": "500.00", "confirmRate": True}, key)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json() == again.json()
    for change in ({"amount": "501"}, {"reference": "x"}, {"receiptLocale": "fr"}):
        other = send(person, {**data, **change}, key)
        assert code(other) == (409, "IDEMPOTENCY_KEY_REUSED")
        assert other.json()["details"] == {"paymentId": first.json()["id"]}
    # Another organization may happen to use the same key.
    neighbour = landlord("Neighbour")
    assert send(neighbour, body(active(neighbour), "500"), key).status_code == 201
    assert pay(person, lease, "500")["receiptNumber"] == 2


def test_twenty_payments_at_once(landlord: LandlordMaker) -> None:
    person = landlord()
    leases = [active(person), active(person)]
    with ThreadPoolExecutor(20) as pool:
        answers = list(pool.map(lambda n: send(person, body(leases[n % 2], "450")), range(20)))
    assert [answer.status_code for answer in answers] == [201] * 20
    assert sorted(answer.json()["receiptNumber"] for answer in answers) == list(range(1, 21))
    for lease in leases:  # 10 x 450 = 9 x 500
        rows = charges(person, lease)
        assert [row["paymentStatus"] for row in rows] == ["PAID"] * 9 + ["UNPAID"] * 3


def test_one_payment_sent_ten_times_at_once(landlord: LandlordMaker) -> None:
    person = landlord()
    data, key = body(active(person), "500"), str(uuid4())
    with ThreadPoolExecutor(10) as pool:
        answers = list(pool.map(lambda _: send(person, data, key), range(10)))
    assert Counter(answer.status_code for answer in answers) == {201: 1, 200: 9}
    assert len({answer.json()["id"] for answer in answers}) == 1
    assert person.get("/payments").json()["meta"]["total"] == 1


def test_a_rent_change_and_payments_at_once(landlord: LandlordMaker) -> None:
    """Whoever comes first, no payment is lost on rent that was replaced."""
    person = landlord()
    lease = active(person)
    change = {"startDate": "2026-07-01", "amount": "600.00", "agreedOn": "2026-06-10"}

    def one(number: int) -> Any:
        if number == 3:
            return act(person, lease, "change-rent", **change)
        return send(person, body(lease, "300"))

    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(one, range(8)))
    results = {code(answer) for answer in answers if not answer.is_success}
    assert results <= {(409, "RENT_ALREADY_PAID")}
    payments = person.get("/payments").json()["data"]
    assert sum(float(one["creditAmount"]) for one in payments) == 0
    received = sum(float(row["paidAmount"]) for row in charges(person, lease))
    assert received == 300 * 7


# ---- credit ----


def test_credit_pays_the_next_lease(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    old = active(person, startDate="2025-06-01", endDate="2026-05-31")
    payment = pay(person, old, "6700")
    assert payment["creditAmount"] == "700.00"
    path = f"/payments/{payment['id']}/allocations"
    assert code(person.post(path, {"leaseId": old["id"]})) == (409, "CHARGE_NOT_PAYABLE")

    renewal = done(act(person, old, "renew", endDate="2027-05-31", rentAmount="500.00"))
    assert code(person.post(path, {"leaseId": renewal["id"]})) == (409, "LEASE_NOT_PAYABLE")
    done(act(person, renewal, "activate", signedOn="2026-05-20"))
    used = done(person.post(path, {"leaseId": renewal["id"]}))
    assert [one["leaseId"] for one in used["allocations"][-2:]] == [renewal["id"]] * 2
    assert used["creditAmount"] == "0.00"
    assert owed(person, renewal, 2) == [("PAID", "0.00"), ("PARTIAL", "300.00")]
    assert code(person.post(path, {"leaseId": renewal["id"]})) == (409, "NO_CREDIT_LEFT")
    assert person.get("/payments", leaseId=renewal["id"]).json()["data"] == [used]
    assert read(person, renewal)["hasPayments"] is True
    log = as_owner(ACTIONS, UUID(payment["id"]))
    assert log == "PAYMENT_RECORDED PAYMENT_CREDIT_USED"


def test_credit_in_the_other_currency(landlord: LandlordMaker) -> None:
    person = landlord()
    set_rate(person, "95000")
    short = active(person, endDate="2026-06-30")
    links = {"tenantId": short["tenantId"]}
    liras = active(person, rentAmount="40000000.00", currency="LBP", **links)
    dollars = active(person, **links)

    # Received in USD without a rate, so using it for rent in LBP needs one.
    path = f"/payments/{pay(person, short, '600')['id']}/allocations"
    use = {"leaseId": liras["id"]}
    assert code(person.post(path, use)) == (422, "EXCHANGE_RATE_REQUIRED")
    slip = {**use, "exchangeRate": "9500"}
    assert code(person.post(path, slip)) == (409, "RATE_CONFIRMATION_REQUIRED")
    used = done(person.post(path, {**use, "exchangeRate": "95000"}))
    assert paid(used)[-1] == ("2026-06-01", "9500000.00", "100.00")
    assert used["exchangeRate"] is None

    # Received in LBP: its own rate is kept, whatever today's is.
    path = f"/payments/{pay(person, short, '8950000', **IN_LBP)['id']}/allocations"
    use = {"leaseId": dollars["id"]}
    refused = person.post(path, {**use, "exchangeRate": "95000"})
    assert field_error(refused) == ("exchangeRate", "ALREADY_SET")
    assert paid(done(person.post(path, use))) == [("2026-06-01", "100.00", "8950000.00")]


def test_credit_for_chosen_rent(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person)
    june, july, *_ = [row["id"] for row in charges(person, lease)]
    payment = pay(person, lease, "600", rentChargeIds=[june])
    path = f"/payments/{payment['id']}/allocations"
    for wrong in ({}, {"leaseId": lease["id"], "rentChargeIds": [july]}):
        assert code(person.post(path, wrong)) == (422, "VALIDATION_ERROR")
    other = active(person)
    assert code(person.post(path, {"leaseId": other["id"]})) == (409, "LEASE_NOT_PAYABLE")
    used = done(person.post(path, {"rentChargeIds": [july]}))
    assert paid(used)[-1] == ("2026-07-01", "100.00", "100.00")


def test_ending_early_turns_later_rent_into_credit(landlord: LandlordMaker) -> None:
    person = landlord()
    lease = active(person)
    payment = pay(person, lease, "1500")
    leave = {"terminatedOn": "2026-06-10", "reason": "Left", "confirmProtectedPeriod": True}
    done(act(person, lease, "terminate", **leave))
    payment = person.get(f"/payments/{payment['id']}").json()
    assert (len(payment["allocations"]), payment["creditAmount"]) == (1, "1000.00")


# ---- cancelling ----


def test_voiding_a_payment(landlord: LandlordMaker, as_owner: AsOwner) -> None:
    person = landlord()
    lease = active(person)
    payment = pay(person, lease, "700")
    path = f"/payments/{payment['id']}"
    assert field_error(person.post(f"{path}/void", {"reason": " "}))[0] == "reason"
    voided = done(person.post(f"{path}/void", WHY))
    assert voided["voidedAt"]
    assert (voided["voidReason"], voided["creditAmount"]) == (WHY["reason"], None)
    assert voided["receiptNumber"] == 1
    assert owed(person, lease, 2) == [("UNPAID", "500.00")] * 2
    assert balance(person, lease) == ("500.00", "0.00")
    assert read(person, lease)["hasPayments"] is False
    already = (409, "PAYMENT_VOIDED")
    assert code(person.post(f"{path}/void", WHY)) == already
    assert code(person.post(f"{path}/allocations", {"leaseId": lease["id"]})) == already
    assert as_owner(ACTIONS, UUID(payment["id"])) == "PAYMENT_RECORDED PAYMENT_VOIDED"
    # Its number stays used, and the lease can be cancelled again.
    assert pay(person, lease, "500")["receiptNumber"] == 2
    assert code(act(person, lease, "cancel", **WHY)) == (409, "LEASE_HAS_PAYMENTS")


# ---- receipts ----


def words(page: Html) -> str:
    return page.partition("</style>")[2]


def test_the_receipt(
    landlord: LandlordMaker, storage: FakeStorage, printer: FakePrinter, as_owner: AsOwner
) -> None:
    person = landlord()
    names = {"nameAr": "الأرز", "address": "Dbayeh <1>", "phone": "+96170000100"}
    done(person.patch("/organizations/current", names))
    lease = active(person)
    payment = pay(person, lease, "50000000", **IN_LBP, receiptLocale="en")
    path = f"/payments/{payment['id']}"
    [page] = printer.pages  # made right after the payment
    for text in ("Cedar Rentals", "Dbayeh &lt;1&gt;", "Karim Haddad", "50,000,000 LBP"):
        assert text in words(page), text
    for text in ("1 USD = 89,500 LBP", "01/07/2026", "58.66 USD", "441.34 USD", "Cash"):
        assert text in words(page), text
    assert "CANCELLED" not in words(page)
    link = done(person.get(f"{path}/receipt"))
    assert link["url"].startswith("http://storage.test/")
    assert len(printer.pages) == 1  # the same file

    # A reprint says the same, although the agency and the tenant have new names now.
    done(person.patch("/organizations/current", {"name": "New Name"}))
    done(person.patch(f"/tenants/{lease['tenantId']}", {"fullName": "Someone Else"}))
    storage.files.clear()
    done(person.get(f"{path}/receipt"))
    assert printer.pages[1] == page

    done(person.post(f"{path}/void", {"reason": "Typed <b>twice"}))
    stamped = words(printer.pages[2])
    assert "CANCELLED" in stamped
    assert "Typed &lt;b&gt;twice" in stamped
    assert done(person.get(f"{path}/receipt"))["url"] != link["url"]
    assert len(printer.pages) == 3
    documents = person.get("/documents", paymentId=payment["id"]).json()["data"]
    names_of_files = [document["fileName"] for document in documents]
    assert names_of_files == ["receipt-1.pdf", "receipt-1.pdf", "receipt-1-void.pdf"]
    for document in documents:
        refused = person.delete(f"/documents/{document['id']}")
        assert code(refused) == (409, "DOCUMENT_NOT_DELETABLE")
    snapshot = "SELECT receipt_snapshot::text FROM app.payments WHERE id = $1"
    assert "Karim Haddad" in as_owner(snapshot, UUID(payment["id"]))


def test_the_receipt_is_in_the_organizations_language(
    landlord: LandlordMaker, printer: FakePrinter
) -> None:
    person = landlord()
    pay(person, active(person), "500")
    assert "إيصال إيجار" in words(printer.pages[0])
    assert "سعر الصرف" not in words(printer.pages[0])


def test_a_payment_stands_without_its_pdf(
    landlord: LandlordMaker, printer: FakePrinter, monkeypatch: pytest.MonkeyPatch
) -> None:
    person = landlord()
    lease = active(person)

    async def broken(page: Html) -> bytes:
        raise RuntimeError("no browser")

    with monkeypatch.context() as patch:
        patch.setattr(printer, "pdf", broken)
        payment = pay(person, lease, "500")
    assert printer.pages == []
    assert done(person.get(f"/payments/{payment['id']}/receipt"))["url"]
    assert len(printer.pages) == 1


# ---- lists, and other organizations ----


def test_the_list(landlord: LandlordMaker) -> None:
    person = landlord()
    one, two = active(person), active(person)
    first = pay(person, one, "10", receivedOn="2026-05-31")
    second = pay(person, two, "1000", **IN_LBP, method="CHEQUE")
    third = pay(person, one, "20")
    done(person.post(f"/payments/{third['id']}/void", WHY))

    def numbers(**filters: str) -> list[int]:
        found = done(person.get("/payments", **filters))["data"]
        return [payment["receiptNumber"] for payment in found]

    assert numbers() == [3, 2, 1]
    assert numbers(tenantId=one["tenantId"]) == [3, 1]
    assert numbers(leaseId=two["id"]) == [second["receiptNumber"]]
    assert numbers(currency="LBP") == numbers(method="CHEQUE") == [2]
    assert numbers(receivedTo="2026-06-01") == [first["receiptNumber"]]
    assert numbers(receivedFrom="2026-06-01", voided="false") == [2]
    assert numbers(voided="true") == [3]
    assert numbers(page="2", pageSize="2") == [1]


def test_another_organization_reaches_nothing(
    landlord: LandlordMaker, printer: FakePrinter
) -> None:
    owner, stranger = landlord(), landlord("Stranger")
    lease, own = active(owner), active(stranger)
    payment = pay(owner, lease, "700", rentChargeIds=[charges(owner, lease)[0]["id"]])
    path, missing = f"/payments/{payment['id']}", (404, "NOT_FOUND")
    assert code(stranger.get(path)) == missing
    assert code(stranger.get(f"{path}/receipt")) == missing
    assert code(stranger.post(f"{path}/void", WHY)) == missing
    assert code(stranger.post(f"{path}/allocations", {"leaseId": own["id"]})) == missing
    assert code(send(stranger, body(lease, "1"))) == missing
    assert code(stranger.post("/payments/preview", body(lease, "1"))) == missing
    theirs = body(own, "1", rentChargeIds=[charges(owner, lease)[1]["id"]])
    assert code(send(stranger, theirs)) == (409, "CHARGE_NOT_PAYABLE")
    for filters in ({}, {"leaseId": lease["id"]}, {"tenantId": lease["tenantId"]}):
        assert stranger.get("/payments", **filters).json()["data"] == []
    # Nor can the owner's credit pay a stranger's rent.
    assert code(owner.post(f"{path}/allocations", {"leaseId": own["id"]})) == missing
    assert owner.get(path).json() == payment
    assert len(printer.pages) == 1
