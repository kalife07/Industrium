"""Rates are LBP per 1 USD. The exact side is stored; only the calculated side is rounded."""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from app.models.enums import Currency

CENT = Decimal("0.01")
LIRA = Decimal(1)
SMALLEST = {Currency.USD: CENT, Currency.LBP: LIRA}


def lbp_to_usd(amount: Decimal, rate: Decimal) -> Decimal:
    return (amount / rate).quantize(CENT, ROUND_HALF_UP)


def usd_to_lbp(amount: Decimal, rate: Decimal) -> Decimal:
    return (amount * rate).quantize(LIRA, ROUND_HALF_UP)


def convert(amount: Decimal, source: Currency, target: Currency, rate: Decimal) -> Decimal:
    if source is target:
        return amount
    return lbp_to_usd(amount, rate) if target is Currency.USD else usd_to_lbp(amount, rate)


def total_in_usd(usd: Decimal, lbp_at_rates: Iterable[tuple[Decimal, Decimal]]) -> Decimal:
    """Adds LBP amounts, each at its own rate. Rounds once, so small errors don't add up."""
    exact = sum((amount / rate for amount, rate in lbp_at_rates), usd)
    return exact.quantize(CENT, ROUND_HALF_UP)
