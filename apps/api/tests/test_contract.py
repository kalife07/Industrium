"""The text of the contract. That Arabic is drawn correctly must be checked by eye."""

import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.errors import ApiError
from app.models import Lease, LeaseCustomRent, Property, Tenant
from app.models.enums import (
    Caza,
    Currency,
    IdDocumentType,
    LanguagePair,
    Locale,
    PaymentFrequency,
    PropertyType,
)
from app.modules.leases.schedule import periods
from app.pdf.markup import Html, html
from app.pdf.names import CAZAS, ID_TYPES, PAYMENT_METHODS, PROPERTY_TYPES
from app.pdf.printer import Printer
from app.pdf.templates.lease_v1 import Contract, Lessor, render

MESSAGES = Path(__file__).parents[2] / "web" / "messages"


def contract(*custom_rents: LeaseCustomRent, **changed: object) -> Contract:
    terms = {
        "start_date": date(2027, 1, 1),
        "end_date": date(2027, 12, 31),
        "signed_on": date(2026, 12, 20),
        "protected_end_date": date(2029, 12, 31),
        "rent_amount": Decimal("1250.50"),
        "currency": Currency.USD,
        "payment_frequency": PaymentFrequency.QUARTERLY,
        "is_seasonal": False,
        "final_period_amount": None,
    }
    lease = Lease(**(terms | changed))
    unit = Property(
        type=PropertyType.APARTMENT,
        caza=Caza.KESERWAN,
        city="Jounieh",
        building='"Marina" & Sons',
        parking_spaces=0,
        has_storage=False,
    )
    tenant = Tenant(
        full_name="Maya <script>alert(1)</script>",
        full_name_ar="مايا خوري",
        phone="+96170000002",
        id_document_type=IdDocumentType.PASSPORT,
        id_document_number="XX0000002",
    )
    lessor = Lessor("Samir Example", "سمير مثال", "+96170000200")
    *_, last = periods(lease.start_date, lease.end_date, lease.payment_frequency)
    return Contract(lease, unit, tenant, lessor, last, custom_rents)


def test_values_are_escaped() -> None:
    page = render(contract(), LanguagePair.AR_EN, Locale.EN)
    assert "<script" not in page
    assert "Maya &lt;script&gt;" in page
    assert "&quot;Marina&quot; &amp; Sons" in page
    assert html(t"<b>{'<i>'}</b>{Html('<i>')}{['<', Html('<u>')]}") == "<b>&lt;i&gt;</b><i>&lt;<u>"


def test_both_languages_say_the_same() -> None:
    page = render(contract(), LanguagePair.AR_FR, Locale.AR)
    for text in (
        "Contrat de bail",
        "عقد إيجار",
        "1\u202f250,50 dollars américains (USD)",
        "par trimestre",
        "<bdi class='number'>1,250.50</bdi> دولار أميركي عن كل ثلاثة أشهر",
        "Maya &lt;",
        "مايا خوري",
        "le\n              texte arabe fait foi",
        "يُعتمد النص العربي",
        "MODÈLE PROVISOIRE",
        "نموذج أولي",
    ):
        assert text in page, text
    assert page.count("<bdi>01/01/2027</bdi>") == page.count("<bdi>31/12/2027</bdi>") == 2
    assert page.count("159/1992") == 2


def test_english_and_lebanese_pounds() -> None:
    lbp = contract(
        rent_amount=Decimal(45_000_000),
        currency=Currency.LBP,
        end_date=date(2027, 12, 15),
        final_period_amount=Decimal(20_000_000),
        is_seasonal=True,
    )
    page = render(lbp, LanguagePair.AR_EN, Locale.EN)
    assert "45,000,000 Lebanese pounds (LBP)" in page
    assert "<bdi class='number'>20,000,000</bdi> ليرة لبنانية" in page
    assert "from <bdi>01/10/2027</bdi> to" in page
    assert "This is a seasonal lease." in page
    assert "هذا الإيجار موسمي" in page
    assert "the English\n              text prevails" in page
    assert "يُعتمد النص الإنكليزي" in page


def test_another_rent_for_some_periods() -> None:
    summer = LeaseCustomRent(
        start_date=date(2027, 7, 1), end_date=date(2027, 9, 30), amount=Decimal(1800)
    )
    french = render(contract(summer), LanguagePair.AR_FR, Locale.AR)
    english = render(contract(summer), LanguagePair.AR_EN, Locale.AR)
    dates = "<bdi>01/07/2027</bdi>", "<bdi>30/09/2027</bdi>"
    assert "Du {} au {} : <bdi>1\u202f800,00 dollars".format(*dates) in french
    assert "From {} to {}: <bdi>1,800.00 US dollars".format(*dates) in english
    for page in (french, english):
        assert "من {} إلى {}: <bdi class='number'>1,800.00</bdi> دولار".format(*dates) in page
        assert "يختلف مبلغ كل دفعة" in page
    assert "يختلف مبلغ كل دفعة" not in render(contract(), LanguagePair.AR_EN, Locale.AR)


def test_what_the_contract_leaves_out() -> None:
    """The protected end date is a question for the lawyer; the signature date is hand-written."""
    page = render(contract(), LanguagePair.AR_EN, Locale.AR)
    for text in ("2029", "20/12/2026", "Parking", "Storage", "Floor", "Property manager", "None"):
        assert text not in page.partition("</style>")[2], text


@pytest.mark.parametrize("locale", list(Locale))
def test_names_match_the_web_app(locale: Locale) -> None:
    messages = json.loads((MESSAGES / f"{locale}.json").read_text())
    found = {
        "cazas": {caza.value: name for caza, name in CAZAS[locale].items()},
        "types": {kind.value: name for kind, name in PROPERTY_TYPES[locale].items()},
        "ids": {kind.value: name for kind, name in ID_TYPES[locale].items()},
        "methods": {method.value: name for method, name in PAYMENT_METHODS[locale].items()},
    }
    assert found == {
        "cazas": messages["caza"],
        "types": messages["propertyType"],
        "ids": messages["idDocumentType"],
        "methods": messages["paymentMethod"],
    }


def test_without_a_browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    with pytest.raises(ApiError) as error:
        asyncio.run(Printer().pdf(Html("<p>x</p>")))
    assert error.value.body.code == "PDF_UNAVAILABLE"
