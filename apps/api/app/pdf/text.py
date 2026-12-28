"""Pieces of text that the documents have in common."""

from datetime import date
from decimal import Decimal

from app.models.enums import Currency
from app.pdf.markup import Html, html

Fact = tuple[str, object]


def facts(known: list[Fact], colon: str = ": ") -> Html:
    """Leaves out what isn't filled in."""
    lines = [
        html(t"<p>{name}{colon}{value if isinstance(value, Html) else isolated(value)}</p>")
        for name, value in known
        if value
    ]
    return Html("".join(lines))


def isolated(value: object) -> Html:
    """Keeps its own direction inside a text of the other one."""
    return html(t"<bdi>{value}</bdi>")


def figure(number: str) -> Html:
    """In Arabic text. The page must give .number its own box."""
    return html(t"<bdi class='number'>{number}</bdi>")


def show_day(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def show_number(amount: Decimal, currency: Currency) -> str:
    return f"{amount:,.2f}" if currency is Currency.USD else f"{amount:,.0f}"
