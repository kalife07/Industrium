"""The demo data is made without the API, so this checks that the API agrees with it."""

from collections.abc import Callable
from datetime import date
from uuid import UUID, uuid4

from app.seed import Demo
from tests.db.conftest import Api, FakePrinter


def test_the_demo_data(
    api: Api, login: Callable[[], UUID], save: Callable[..., None], printer: FakePrinter
) -> None:
    person = api.as_user(login())
    save(*Demo(person.user, date(2026, 6, 15)).build())
    month = {"from": "2026-06-01", "to": "2026-06-30"}
    summary = person.get("/dashboard/summary", **month).json()
    owed = {row["currency"]: row["outstanding"] for row in summary["rent"]}
    assert owed == {"USD": "1300.00", "LBP": "45000000.00"}
    assert summary["occupancy"]["rate"] == "0.80"

    payments = person.get("/payments", pageSize="100").json()["data"]
    numbers = [payment["receiptNumber"] for payment in payments]
    assert numbers == list(range(len(payments), 0, -1))
    days = [payment["receivedOn"] for payment in payments]
    assert days == sorted(days, reverse=True)
    credits = [payment["creditAmount"] for payment in payments]
    assert credits.count("150.00") == 1  # the only one paid in advance
    [cancelled] = [payment for payment in payments if payment["voidedAt"]]
    for payment in (payments[0], cancelled):
        assert person.get(f"/payments/{payment['id']}/receipt").is_success
        assert f">{payment['receiptNumber']}<" in printer.pages[-1]

    # The next receipt continues the numbers.
    new = {"leaseId": payments[0]["leaseId"], "amount": "1", "currency": "USD", "method": "CASH"}
    key = {"Idempotency-Key": str(uuid4())}
    answer = person.post(
        "/payments", {**new, "receivedOn": "2026-06-15", "exchangeRate": "89500"}, **key
    )
    assert answer.json()["receiptNumber"] == len(payments) + 1
