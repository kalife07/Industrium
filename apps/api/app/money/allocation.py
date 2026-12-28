"""Which rent a payment pays. See docs/database.md, section 6."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.models.enums import Currency
from app.money.conversion import SMALLEST, convert


class RateMissingError(Exception):
    """The payment and the rent are in different currencies."""


@dataclass(frozen=True)
class Owed:
    """What is still unpaid of one rent charge."""

    charge_id: UUID
    amount: Decimal
    currency: Currency


@dataclass(frozen=True)
class Share:
    """The part of a payment that goes to one charge."""

    charge: Owed
    in_charge_currency: Decimal
    in_payment_currency: Decimal
    rate: Decimal | None
    """Only when the currencies differ."""


def allocate(
    amount: Decimal, currency: Currency, rate: Decimal | None, owed: Iterable[Owed]
) -> tuple[list[Share], Decimal]:
    """Pays the charges in the order given. Returns the shares and what is left.

    A charge paid in full keeps its exact amount, and the payment's side is calculated. When the
    payment runs out, its own side is exact instead, so no money is ever lost to rounding.
    """
    left = amount
    shares = []
    for charge in owed:
        if not left:
            break
        if charge.currency is currency:
            part = min(left, charge.amount)
            share = Share(charge, part, part, None)
        else:
            if rate is None:
                raise RateMissingError
            whole = convert(charge.amount, charge.currency, currency, rate)
            cost = max(whole, SMALLEST[currency])  # even the last few liras cost a cent
            if cost <= left:
                share = Share(charge, charge.amount, cost, rate)
            else:
                part = min(convert(left, currency, charge.currency, rate), charge.amount)
                share = Share(charge, part, left, rate)
        if not share.in_charge_currency:
            continue  # what is left isn't worth a cent
        shares.append(share)
        left -= share.in_payment_currency
    return shares, left
