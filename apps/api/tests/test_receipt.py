"""The text of the receipt. That Arabic is drawn correctly must be checked by eye."""

from datetime import date
from decimal import Decimal

from app.models.enums import Caza, Currency, Locale, PaymentMethod, PropertyType
from app.pdf.templates.receipt_v1 import WORDS, PaidPeriod, Party, Receipt, Unit, Voided, render


def receipt(locale: Locale = Locale.EN, **changed: object) -> Receipt:
    given: dict[str, object] = {
        "locale": locale,
        "number": 42,
        "issuer": Party(name="Cedar & Sons", name_ar="الأرز"),
        "issuer_phone": "+96170000200",
        "issuer_address": None,
        "owner": Party(name="Samir Example"),
        "tenant": Party(name="Maya <script>", name_ar="مايا خوري"),
        "unit": Unit(
            type=PropertyType.APARTMENT,
            caza=Caza.KESERWAN,
            city="Jounieh",
            reference="A-3",
            building='"Marina"',
            neighborhood=None,
            floor="3",
        ),
        "received_on": date(2026, 6, 15),
        "amount": Decimal(50_000_000),
        "currency": Currency.LBP,
        "method": PaymentMethod.CASH,
        "reference": None,
        "exchange_rate": Decimal("89500.5000"),
        "periods": [
            PaidPeriod(
                period_start=date(2026, 6, 1),
                period_end=date(2026, 6, 30),
                currency=Currency.USD,
                amount=Decimal("1500.00"),
                amount_paid=Decimal(44_750_000),
                still_owed=Decimal("0.50"),
            )
        ],
        "credit": Decimal(5_250_000),
    }
    return Receipt.model_validate(given | changed)


def words(page: str) -> str:
    return page.partition("</style>")[2]


def test_the_same_in_three_languages() -> None:
    expected = {
        Locale.EN: ["1 USD = 89,500.5 LBP", "1,500.00 USD", "50,000,000 LBP", "Cash", "A-3"],
        Locale.FR: ["89\u202f500,5 LBP", "1\u202f500,00 USD", "50\u202f000\u202f000 LBP"],
        Locale.AR: ["50,000,000</bdi> ليرة لبنانية", "نقدًا", "مايا خوري", "الأرز"],
    }
    for locale, texts in expected.items():
        page = words(render(receipt(locale)))
        for text in [*texts, "15/06/2026", "01/06/2026", "Samir Example", ">42<"]:
            assert text in page, (locale, text)
        assert WORDS[locale]["void"] not in page
        assert WORDS[locale].keys() == WORDS[Locale.EN].keys()


def test_values_are_escaped() -> None:
    reason = Voided(on=date(2026, 6, 16), reason="<i>Twice</i>")
    page = words(render(receipt(reference="<b>"), reason))
    assert "Maya &lt;script&gt;" in page
    assert "&quot;Marina&quot;" in page
    assert "Cedar &amp; Sons" in page
    assert "&lt;b&gt;" in page
    assert "&lt;i&gt;Twice" in page
    assert "CANCELLED" in page


def test_lines_that_say_nothing_are_left_out() -> None:
    bare = receipt(owner=None, exchange_rate=None, credit=Decimal(0), periods=[])
    page = words(render(bare))
    for name in ("owner", "rate", "reference", "credit", "period"):
        assert WORDS[Locale.EN][name] not in page, name


def test_it_reads_back_what_it_saved() -> None:
    saved = receipt().model_dump(mode="json")
    assert Receipt.model_validate(saved) == receipt()
