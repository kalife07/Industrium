from decimal import Decimal as D
from itertools import product
from uuid import uuid4

import pytest

from app.models.enums import Currency
from app.money.allocation import Owed, RateMissingError, allocate

USD, LBP = Currency.USD, Currency.LBP
RATE = D("89500.0000")


def owed(currency: Currency, *amounts: str) -> list[Owed]:
    return [Owed(uuid4(), D(amount), currency) for amount in amounts]


def shares(
    amount: str, currency: Currency, rate: D | None, charges: list[Owed]
) -> tuple[list[tuple[str, str]], str]:
    paid, left = allocate(D(amount), currency, rate, charges)
    assert all((one.rate is not None) is (one.charge.currency is not currency) for one in paid)
    return [(str(one.in_charge_currency), str(one.in_payment_currency)) for one in paid], str(left)


def test_the_example_in_the_design() -> None:
    assert shares("100000000", LBP, RATE, owed(USD, *["500.00"] * 4)) == (
        [("500.00", "44750000"), ("500.00", "44750000"), ("117.32", "10500000")],
        "0",
    )


def test_the_same_currency() -> None:
    rent = owed(USD, "300.00", "500.00")
    assert shares("200.00", USD, None, rent) == ([("200.00", "200.00")], "0.00")
    assert shares("300.00", USD, None, rent) == ([("300.00", "300.00")], "0.00")
    paid = [("300.00", "300.00"), ("500.00", "500.00")]
    assert shares("1000.00", USD, None, rent) == (paid, "200.00")
    assert shares("50.00", USD, None, []) == ([], "50.00")


def test_usd_for_rent_in_lbp() -> None:
    rent = owed(LBP, "45000000", "45000000")
    assert shares("502.79", USD, RATE, rent) == ([("45000000", "502.79")], "0.00")
    assert shares("600.00", USD, RATE, rent) == (
        [("45000000", "502.79"), ("8700295", "97.21")],
        "0.00",
    )


def test_a_few_liras_short_still_pays_the_rent() -> None:
    """USD 499.9955 is USD 500.00, and what was received stays exact."""
    rent = owed(USD, "500.00")
    assert shares("44749600", LBP, RATE, rent) == ([("500.00", "44749600")], "0")
    assert shares("44749000", LBP, RATE, rent) == ([("499.99", "44749000")], "0")


def test_too_little_to_convert_stays_credit() -> None:
    assert shares("44750400", LBP, RATE, owed(USD, "500.00", "500.00")) == (
        [("500.00", "44750000")],
        "400",
    )
    assert shares("1.00", USD, RATE, owed(LBP, "100")) == ([("100", "0.01")], "0.99")


def test_a_rate_is_needed_only_to_convert() -> None:
    with pytest.raises(RateMissingError):
        allocate(D("10.00"), USD, None, owed(LBP, "100"))
    assert shares("10.00", USD, None, [*owed(USD, "10.00"), *owed(LBP, "100")])[1] == "0.00"


def test_nothing_is_lost_or_paid_twice() -> None:
    """The same limits as the check_allocation trigger in the database."""
    amounts = ("0.01", "1.00", "333.33", "500.00", "1234.56", "99999.99")
    rates = (D("1507.5000"), RATE, D("89777.7777"))
    for amount, one, two, rate, currency in product(amounts, amounts, amounts, rates, Currency):
        received = D(amount) if currency is USD else max(D(1), (D(amount) * rate).quantize(D(1)))
        rent = [*owed(USD, one), *owed(LBP, str(max(D(1), (D(two) * rate).quantize(D(1)))))]
        paid, left = allocate(received, currency, rate, rent)
        assert left >= 0
        assert sum(share.in_payment_currency for share in paid) + left == received
        for share in paid:
            assert 0 < share.in_charge_currency <= share.charge.amount
            assert share.in_payment_currency > 0
            if share.rate:
                usd, lbp = share.in_charge_currency, share.in_payment_currency
                if currency is USD:
                    usd, lbp = lbp, usd
                assert abs(lbp - usd * rate) <= max(rate * D("0.01"), D(1))
