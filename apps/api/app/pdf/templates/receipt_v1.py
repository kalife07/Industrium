"""The receipt, version 1.

A payment keeps everything printed here, so a reprint is identical whatever changed since. Never
change the wording of a version that was already used: add a new file.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.models.enums import Caza, Currency, Locale, PaymentMethod, PropertyType
from app.pdf.markup import Html, html
from app.pdf.names import CAZAS, PAYMENT_METHODS, PROPERTY_TYPES
from app.pdf.printer import font_faces
from app.pdf.text import figure, isolated, show_day, show_number

VERSION: Literal["v1"] = "v1"


class Party(BaseModel):
    name: str
    name_ar: str | None = None

    def in_language(self, locale: Locale) -> str:
        return (self.name_ar if locale is Locale.AR else None) or self.name


class Unit(BaseModel):
    type: PropertyType
    caza: Caza
    city: str
    reference: str | None
    building: str | None
    neighborhood: str | None
    floor: str | None


class PaidPeriod(BaseModel):
    period_start: date
    period_end: date
    currency: Currency
    amount: Decimal
    """In the currency of the rent."""
    amount_paid: Decimal
    """The same in the currency of the payment."""
    still_owed: Decimal


class Receipt(BaseModel):
    version: Literal["v1"] = VERSION
    locale: Locale
    number: int
    issuer: Party
    issuer_phone: str | None
    issuer_address: str | None
    owner: Party | None
    """When the agency collects for one of the owners it works for."""
    tenant: Party
    unit: Unit
    received_on: date
    amount: Decimal
    currency: Currency
    method: PaymentMethod
    reference: str | None
    exchange_rate: Decimal | None
    """Only when it was used to convert."""
    periods: list[PaidPeriod]
    credit: Decimal


class Voided(BaseModel):
    on: date
    reason: str


Words = dict[str, str]
WORDS: dict[Locale, Words] = {
    Locale.EN: {
        "title": "Rent receipt",
        "number": "Receipt no.",
        "received_on": "Received on",
        "tenant": "Received from",
        "amount": "Amount received",
        "method": "Payment method",
        "reference": "Reference",
        "unit": "Property",
        "floor": "Floor",
        "owner": "On behalf of",
        "rate": "Exchange rate",
        "period": "Rent period",
        "paid": "Paid",
        "owed": "Still owed",
        "credit": "Paid in advance, not yet used",
        "signature": "Signature",
        "void": "CANCELLED",
        "void_on": "Cancelled on",
        "reason": "Reason",
    },
    Locale.FR: {
        "title": "Reçu de loyer",
        "number": "Reçu n°",
        "received_on": "Date de réception",
        "tenant": "Reçu de",
        "amount": "Montant reçu",
        "method": "Mode de paiement",
        "reference": "Référence",
        "unit": "Bien",
        "floor": "Étage",
        "owner": "Pour le compte de",
        "rate": "Taux de change",
        "period": "Période de loyer",
        "paid": "Payé",
        "owed": "Reste dû",
        "credit": "Payé d’avance, pas encore utilisé",
        "signature": "Signature",
        "void": "ANNULÉ",
        "void_on": "Annulé le",
        "reason": "Motif",
    },
    Locale.AR: {
        "title": "إيصال إيجار",
        "number": "رقم الإيصال",
        "received_on": "تاريخ القبض",
        "tenant": "استلمنا من",
        "amount": "المبلغ المقبوض",
        "method": "طريقة الدفع",
        "reference": "المرجع",
        "unit": "العقار",
        "floor": "الطابق",
        "owner": "بالنيابة عن",
        "rate": "سعر الصرف",
        "period": "فترة الإيجار",
        "paid": "المدفوع",
        "owed": "الباقي",
        "credit": "مدفوع مسبقًا ولم يُستعمل بعد",
        "signature": "التوقيع",
        "void": "ملغى",
        "void_on": "أُلغي في",
        "reason": "السبب",
    },
}

STYLE = """
@page { size: A5; margin: 12mm }
* { box-sizing: border-box }
body { margin: 0; font: 11pt/1.45 Amiri; color: #0f172a }
header { padding-bottom: 3mm; border-bottom: 0.5mm solid #0f172a }
header p { margin: 0 } header strong { font-size: 14pt }
h1 { margin: 4mm 0 2mm; font-size: 17pt }
table { width: 100%; border-collapse: collapse; margin-bottom: 4mm }
th, td { padding: 1.2mm 0; vertical-align: top; text-align: start; font-weight: 400;
  border-bottom: 0.2mm solid #cbd5e1; overflow-wrap: anywhere }
.facts th { width: 38%; color: #475569 } .facts .main td { font-weight: 700; font-size: 13pt }
.periods th { color: #475569 }
.periods th + th, .periods td + td { text-align: end; padding-inline-start: 3mm }
tr, .sign { break-inside: avoid }
/* Its own box, or the font uses the Arabic decimal point, which looks like a raised dot. */
.number, .period { display: inline-block; white-space: nowrap }
.converted { display: block; color: #475569; font-size: 9.5pt }
.sign { width: 55%; margin-inline-start: auto } .sign div { height: 20mm;
  border-bottom: 0.2mm solid #64748b }
.void { position: fixed; inset: 0; display: flex; align-items: center; justify-content: center;
  color: #b91c1c; opacity: 0.35; font-size: 64pt; font-weight: 700; transform: rotate(-30deg) }
.voided { margin: 0 0 3mm; color: #b91c1c; font-weight: 700 }
"""


def render(receipt: Receipt, voided: Voided | None = None) -> Html:
    locale, words = receipt.locale, WORDS[receipt.locale]
    direction = "rtl" if locale is Locale.AR else "ltr"
    contact = " · ".join(isolated(one) for one in _contact(receipt))
    stamp = (
        html(t"""<div class="void">{words["void"]}</div>
          <p class="voided">{words["void_on"]} {isolated(show_day(voided.on))}.
            {words["reason"]}: {isolated(voided.reason)}</p>""")
        if voided
        else ""
    )
    return html(t"""<!doctype html>
      <html lang="{locale}" dir="{direction}"><head><meta charset="utf-8">
      <title>{words["title"]}</title><style>{font_faces()}{Html(STYLE)}</style></head><body>
      <header><p><strong><bdi>{receipt.issuer.in_language(locale)}</bdi></strong></p>
        <p>{Html(contact)}</p></header>
      <h1>{words["title"]}</h1>{stamp}
      {_facts(receipt, words)}{_periods(receipt, words)}
      <div class="sign">{words["signature"]}<div></div></div>
      </body></html>""")


def _contact(receipt: Receipt) -> list[str]:
    return [one for one in (receipt.issuer_address, receipt.issuer_phone) if one]


def _money(amount: Decimal, currency: Currency, locale: Locale) -> Html:
    number = show_number(amount, currency)
    if locale is Locale.AR:
        name = "دولار أميركي" if currency is Currency.USD else "ليرة لبنانية"
        return html(t"{figure(number)} {name}")
    if locale is Locale.FR:
        number = number.replace(",", "\u202f").replace(".", ",")
    return html(t"<bdi class='number'>{number} {currency}</bdi>")


def _facts(receipt: Receipt, words: Words) -> Html:
    locale = receipt.locale
    rate = receipt.exchange_rate
    lines = [
        ("number", isolated(receipt.number)),
        ("received_on", isolated(show_day(receipt.received_on))),
        ("tenant", isolated(receipt.tenant.in_language(locale))),
        ("amount", _money(receipt.amount, receipt.currency, locale)),
        ("method", PAYMENT_METHODS[locale][receipt.method]),
        ("reference", receipt.reference and isolated(receipt.reference)),
        ("unit", _unit(receipt.unit, locale, words)),
        ("owner", receipt.owner and isolated(receipt.owner.in_language(locale))),
        ("rate", rate and _rate(rate, locale)),
    ]
    rows = [
        html(t"""<tr class="{"main" if name == "amount" else ""}">
          <th scope="row">{words[name]}</th><td>{value}</td></tr>""")
        for name, value in lines
        if value
    ]
    return html(t"<table class='facts'>{rows}</table>")


def _rate(rate: Decimal, locale: Locale) -> Html:
    """1 USD = 89,500 LBP, without zeros at the end."""
    whole, _, rest = f"{rate:,.4f}".partition(".")
    number = f"{whole}.{rest.rstrip('0')}".rstrip(".")
    if locale is Locale.AR:
        return html(t"{figure('1')} دولار أميركي = {figure(number)} ليرة لبنانية")
    if locale is Locale.FR:
        number = number.replace(",", "\u202f").replace(".", ",")
    return html(t"<bdi class='number'>1 USD = {number} LBP</bdi>")


def _unit(unit: Unit, locale: Locale, words: Words) -> Html:
    parts = [
        unit.reference,
        PROPERTY_TYPES[locale][unit.type],
        unit.building,
        unit.floor and f"{words['floor']} {unit.floor}",
        unit.neighborhood,
        unit.city,
        CAZAS[locale][unit.caza],
    ]
    return Html(" - ".join(isolated(part) for part in parts if part))


def _periods(receipt: Receipt, words: Words) -> Html:
    locale = receipt.locale
    rows = [
        html(t"""<tr><td>{_dates(one)}</td><td>{_money(one.amount, one.currency, locale)}
          {_converted(one, receipt)}</td>
          <td>{_money(one.still_owed, one.currency, locale)}</td></tr>""")
        for one in receipt.periods
    ]
    table = (
        html(t"""<table class="periods"><thead><tr><th scope="col">{words["period"]}</th>
          <th scope="col">{words["paid"]}</th><th scope="col">{words["owed"]}</th></tr></thead>
          <tbody>{rows}</tbody></table>""")
        if rows
        else ""
    )
    credit = _money(receipt.credit, receipt.currency, locale)
    left = (
        html(t"""<table class="facts"><tr><th scope="row">{words["credit"]}</th>
          <td>{credit}</td></tr></table>""")
        if receipt.credit
        else ""
    )
    return html(t"{table}{left}")


def _dates(one: PaidPeriod) -> Html:
    """Each date in its own box, so the first day comes first in Arabic too."""
    first, last = show_day(one.period_start), show_day(one.period_end)
    return html(t"<bdi class='period'>{first}</bdi> - <bdi class='period'>{last}</bdi>")


def _converted(one: PaidPeriod, receipt: Receipt) -> Html:
    if one.currency is receipt.currency:
        return Html("")
    paid = _money(one.amount_paid, receipt.currency, receipt.locale)
    return html(t"<span class='converted'>{paid}</span>")
