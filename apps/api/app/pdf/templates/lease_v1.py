"""The bilingual lease, version 1.

DRAFT WORDING, until a Lebanese lawyer has approved it. It states only what the landlord entered
and the laws the plan names. Never change the wording of a version that was already used: add a
new file, so that each lease keeps the version it was made from. (The rents for some of the periods
were added later: they appear only in leases that couldn't be entered before.)
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.models.enums import (
    Currency,
    IdDocumentType,
    LanguagePair,
    Locale,
    PaymentFrequency,
)
from app.models.rentals import Lease, LeaseCustomRent, Property, Tenant
from app.modules.leases.schedule import Period
from app.pdf.markup import Html, html
from app.pdf.names import CAZAS, ID_TYPES, PROPERTY_TYPES
from app.pdf.printer import font_faces

VERSION = "v1-draft"
OTHER_LANGUAGE = {LanguagePair.AR_FR: Locale.FR, LanguagePair.AR_EN: Locale.EN}


@dataclass(frozen=True)
class Lessor:
    name: str
    name_ar: str | None
    phone: str | None
    manager: str | None = None
    """The agency, when the lessor is one of the owners it works for."""
    manager_ar: str | None = None


@dataclass(frozen=True)
class Contract:
    lease: Lease
    property: Property
    tenant: Tenant
    lessor: Lessor
    last_period: Period
    custom_rents: Sequence[LeaseCustomRent] = ()


@dataclass(frozen=True)
class Clause:
    title: str
    body: Html


Fact = tuple[str, object]


def render(contract: Contract, languages: LanguagePair, prevailing: Locale) -> Html:
    other = OTHER_LANGUAGE[languages]
    write_other = _french if other is Locale.FR else _english
    left, right = write_other(contract, prevailing), _arabic(contract, prevailing, other)
    titles = {Locale.FR: "Contrat de bail", Locale.EN: "Lease agreement"}
    draft = {
        Locale.FR: "MODÈLE PROVISOIRE, non validé par un avocat",
        Locale.EN: "DRAFT TEMPLATE, not approved by a lawyer",
    }
    rows = [
        html(t"""<tr>
          <td lang="{other}" dir="ltr"><h2>{number}. {a.title}</h2>{a.body}</td>
          <td lang="ar" dir="rtl"><h2>{number}. {b.title}</h2>{b.body}</td>
        </tr>""")
        for number, (a, b) in enumerate(zip(left, right, strict=True), start=1)
    ]
    notice = f"{draft[other]} · نموذج أولي لم يوافق عليه محامٍ"
    style = Html(STYLE.replace("NOTICE", notice))
    return html(t"""<!doctype html>
      <html lang="{other}"><head><meta charset="utf-8"><title>{titles[other]}</title>
      <style>{font_faces()}{style}</style></head><body><table>
        <tr class="title"><td lang="{other}" dir="ltr"><h1>{titles[other]}</h1></td>
          <td lang="ar" dir="rtl"><h1>عقد إيجار</h1></td></tr>
        {rows}
      </table></body></html>""")


STYLE = """
@page { size: A4; margin: 20mm 14mm 18mm;
  @top-center { content: "NOTICE"; font: 700 9pt Amiri; color: #b91c1c }
  @bottom-center { content: counter(page) " / " counter(pages); font: 9pt Amiri; color: #475569 } }
* { box-sizing: border-box }
body { margin: 0; font: 11.5pt/1.5 Amiri; color: #0f172a }
table { width: 100%; table-layout: fixed; border-collapse: collapse }
tr { break-inside: avoid }
td { width: 50%; vertical-align: top; padding: 2.5mm 4mm; border-bottom: 0.3mm solid #cbd5e1;
  text-align: start; overflow-wrap: anywhere }
td:first-child { border-right: 0.3mm solid #cbd5e1 }
.title td { text-align: center; border-bottom-width: 0.6mm }
h1 { margin: 0; font-size: 19pt } h2 { margin: 0 0 1mm; font-size: 12.5pt } p { margin: 0 0 1mm }
/* Its own box, or the font uses the Arabic decimal point, which looks like a raised dot. */
.number { display: inline-block }
.line { height: 8mm; border-bottom: 0.2mm dotted #64748b }
.sign { height: 24mm; margin: 1mm 0 2mm; border: 0.2mm solid #94a3b8 }
"""


def _facts(facts: list[Fact], colon: str = ": ") -> Html:
    """Leaves out what isn't filled in."""
    lines = [
        html(t"<p>{name}{colon}{value if isinstance(value, Html) else _isolated(value)}</p>")
        for name, value in facts
        if value
    ]
    return Html("".join(lines))


def _isolated(value: object) -> Html:
    """Keeps its own direction inside a text of the other one."""
    return html(t"<bdi>{value}</bdi>")


def _figure(number: str) -> Html:
    return html(t"<bdi class='number'>{number}</bdi>")


def _day(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def _number(amount: Decimal, currency: Currency) -> str:
    return f"{amount:,.2f}" if currency is Currency.USD else f"{amount:,.0f}"


def _custom_rents(
    contract: Contract, intro: str, line: Callable[[Html, Html, Decimal], Html]
) -> Html:
    """One line for each, from its first to its last day."""
    if not contract.custom_rents:
        return Html("")
    lines = [
        line(_isolated(_day(rent.start_date)), _isolated(_day(rent.end_date)), rent.amount)
        for rent in contract.custom_rents
    ]
    return html(t"<p>{intro}</p>{lines}")


def _place(contract: Contract, language: Locale) -> Html:
    unit = contract.property
    parts = (unit.building, unit.neighborhood, unit.city, CAZAS[language][unit.caza])
    return Html(" - ".join(_isolated(part) for part in parts if part))


def _signatures(date_label: str, names: tuple[str, str]) -> Html:
    """The date is written by hand when both sign, so the paper can't disagree with the app."""
    boxes = [html(t'<p>{name}</p><div class="sign"></div>') for name in names]
    return html(t"<p>{date_label}<bdi dir='ltr'>____ / ____ / ________</bdi></p>{boxes}")


LINES = Html('<div class="line"></div>' * 4)


def _id_number(tenant: Tenant, language: Locale) -> tuple[str, str | None]:
    kind = tenant.id_document_type or IdDocumentType.ID_CARD
    return ID_TYPES[language][kind], tenant.id_document_number


def _french(contract: Contract, prevailing: Locale) -> list[Clause]:
    lease, unit, tenant, lessor = (
        contract.lease,
        contract.property,
        contract.tenant,
        contract.lessor,
    )
    language = Locale.FR
    every = {
        PaymentFrequency.MONTHLY: "par mois",
        PaymentFrequency.QUARTERLY: "par trimestre",
        PaymentFrequency.SEMI_ANNUAL: "par semestre",
        PaymentFrequency.ANNUAL: "par an",
    }[lease.payment_frequency]
    money = "dollars américains (USD)" if lease.currency is Currency.USD else "livres libanaises"

    def amount(value: Decimal) -> str:
        number = _number(value, lease.currency).replace(",", "\u202f").replace(".", ",")
        return f"{number} {money}"

    seasonal = html(t"<p>Il s’agit d’une location saisonnière.</p>") if lease.is_seasonal else ""
    last = contract.last_period
    final = (
        html(t"""<p>Pour la dernière période, plus courte, du <bdi>{_day(last.start)}</bdi> au
          <bdi>{_day(last.end)}</bdi> : <bdi>{amount(lease.final_period_amount)}</bdi>.</p>""")
        if lease.final_period_amount
        else ""
    )
    custom = _custom_rents(
        contract,
        "Pour les périodes suivantes, le montant de chaque échéance est différent :",
        lambda start, end, value: html(t"<p>Du {start} au {end} : <bdi>{amount(value)}</bdi>.</p>"),
    )
    text = "arabe" if prevailing is Locale.AR else "français"
    return [
        Clause(
            "Les parties",
            _facts(
                [
                    ("Le bailleur", lessor.name),
                    ("Téléphone", lessor.phone),
                    ("Gestionnaire du bien", lessor.manager),
                    ("Le locataire", tenant.full_name),
                    _id_number(tenant, language),
                    ("Téléphone", tenant.phone),
                ],
                " : ",
            ),
        ),
        Clause(
            "Le bien loué",
            _facts(
                [
                    ("Type", PROPERTY_TYPES[language][unit.type]),
                    ("Adresse", _place(contract, language)),
                    ("Étage", unit.floor),
                    ("Surface", unit.area_m2 and f"{unit.area_m2:f} m²".replace(".", ",")),
                    ("Places de parking", unit.parking_spaces),
                    ("Débarras", "oui" if unit.has_storage else None),
                    ("Zone foncière", unit.cadastral_zone),
                    ("Numéro de parcelle", unit.parcel_number),
                    ("Numéro de section", unit.section_number),
                ],
                " : ",
            ),
        ),
        Clause(
            "Durée",
            html(t"""<p>Du <bdi>{_day(lease.start_date)}</bdi> au
              <bdi>{_day(lease.end_date)}</bdi> inclus.</p>{seasonal}"""),
        ),
        Clause(
            "Loyer",
            html(t"""<p><bdi>{amount(lease.rent_amount)}</bdi> {every}, payable d’avance le premier
              jour de chaque période.</p>{custom}{final}"""),
        ),
        Clause("Conditions particulières", LINES),
        Clause(
            "Droit applicable",
            html(t"""<p>Le présent bail est soumis à la loi n° <bdi>159/1992</bdi> et au Code des
              obligations et des contrats.</p>"""),
        ),
        Clause(
            "Langue",
            html(t"""<p>Le présent bail est rédigé en arabe et en français. En cas de divergence, le
              texte {text} fait foi.</p>"""),
        ),
        Clause("Signatures", _signatures("Fait le ", ("Le bailleur", "Le locataire"))),
    ]


def _english(contract: Contract, prevailing: Locale) -> list[Clause]:
    lease, unit, tenant, lessor = (
        contract.lease,
        contract.property,
        contract.tenant,
        contract.lessor,
    )
    language = Locale.EN
    every = {
        PaymentFrequency.MONTHLY: "per month",
        PaymentFrequency.QUARTERLY: "per quarter",
        PaymentFrequency.SEMI_ANNUAL: "per half-year",
        PaymentFrequency.ANNUAL: "per year",
    }[lease.payment_frequency]
    money = "US dollars (USD)" if lease.currency is Currency.USD else "Lebanese pounds (LBP)"

    def amount(value: Decimal) -> str:
        return f"{_number(value, lease.currency)} {money}"

    seasonal = html(t"<p>This is a seasonal lease.</p>") if lease.is_seasonal else ""
    last = contract.last_period
    final = (
        html(t"""<p>For the last, shorter period, from <bdi>{_day(last.start)}</bdi> to
          <bdi>{_day(last.end)}</bdi>: <bdi>{amount(lease.final_period_amount)}</bdi>.</p>""")
        if lease.final_period_amount
        else ""
    )
    custom = _custom_rents(
        contract,
        "For the following periods, the amount of each payment is different:",
        lambda start, end, value: html(
            t"<p>From {start} to {end}: <bdi>{amount(value)}</bdi>.</p>"
        ),
    )
    text = "Arabic" if prevailing is Locale.AR else "English"
    return [
        Clause(
            "The parties",
            _facts(
                [
                    ("The lessor", lessor.name),
                    ("Phone", lessor.phone),
                    ("Property manager", lessor.manager),
                    ("The tenant", tenant.full_name),
                    _id_number(tenant, language),
                    ("Phone", tenant.phone),
                ]
            ),
        ),
        Clause(
            "The property",
            _facts(
                [
                    ("Type", PROPERTY_TYPES[language][unit.type]),
                    ("Address", _place(contract, language)),
                    ("Floor", unit.floor),
                    ("Area", unit.area_m2 and f"{unit.area_m2:f} m²"),
                    ("Parking spaces", unit.parking_spaces),
                    ("Storage room", "yes" if unit.has_storage else None),
                    ("Cadastral zone", unit.cadastral_zone),
                    ("Parcel number", unit.parcel_number),
                    ("Section number", unit.section_number),
                ]
            ),
        ),
        Clause(
            "Term",
            html(t"""<p>From <bdi>{_day(lease.start_date)}</bdi> to
              <bdi>{_day(lease.end_date)}</bdi>, both days included.</p>{seasonal}"""),
        ),
        Clause(
            "Rent",
            html(t"""<p><bdi>{amount(lease.rent_amount)}</bdi> {every}, payable in advance on the
              first day of each period.</p>{custom}{final}"""),
        ),
        Clause("Special terms", LINES),
        Clause(
            "Governing law",
            html(t"""<p>This lease is governed by Law No. <bdi>159/1992</bdi> and the Code of
              Obligations and Contracts.</p>"""),
        ),
        Clause(
            "Language",
            html(t"""<p>This lease is written in Arabic and English. If the two differ, the {text}
              text prevails.</p>"""),
        ),
        Clause("Signatures", _signatures("Signed on ", ("The lessor", "The tenant"))),
    ]


def _arabic(contract: Contract, prevailing: Locale, other: Locale) -> list[Clause]:
    lease, unit, tenant, lessor = (
        contract.lease,
        contract.property,
        contract.tenant,
        contract.lessor,
    )
    language = Locale.AR
    every = {
        PaymentFrequency.MONTHLY: "عن كل شهر",
        PaymentFrequency.QUARTERLY: "عن كل ثلاثة أشهر",
        PaymentFrequency.SEMI_ANNUAL: "عن كل ستة أشهر",
        PaymentFrequency.ANNUAL: "عن كل سنة",
    }[lease.payment_frequency]
    money = "دولار أميركي" if lease.currency is Currency.USD else "ليرة لبنانية"

    def amount(value: Decimal) -> Html:
        return html(t"{_figure(_number(value, lease.currency))} {money}")

    seasonal = html(t"<p>هذا الإيجار موسمي.</p>") if lease.is_seasonal else ""
    last = contract.last_period
    final = (
        html(t"""<p>بدل الفترة الأخيرة الأقصر، من <bdi>{_day(last.start)}</bdi> إلى
          <bdi>{_day(last.end)}</bdi>، هو {amount(lease.final_period_amount)}.</p>""")
        if lease.final_period_amount
        else ""
    )
    custom = _custom_rents(
        contract,
        "يختلف مبلغ كل دفعة خلال الفترات التالية:",
        lambda start, end, value: html(t"<p>من {start} إلى {end}: {amount(value)}.</p>"),
    )
    other_name = "الفرنسية" if other is Locale.FR else "الإنكليزية"
    other_text = "الفرنسي" if other is Locale.FR else "الإنكليزي"
    text = "العربي" if prevailing is Locale.AR else other_text
    return [
        Clause(
            "الفريقان",
            _facts(
                [
                    ("المؤجّر", lessor.name_ar or lessor.name),
                    ("الهاتف", lessor.phone),
                    ("مدير العقار", lessor.manager_ar or lessor.manager),
                    ("المستأجر", tenant.full_name_ar or tenant.full_name),
                    _id_number(tenant, language),
                    ("الهاتف", tenant.phone),
                ]
            ),
        ),
        Clause(
            "المأجور",
            _facts(
                [
                    ("النوع", PROPERTY_TYPES[language][unit.type]),
                    ("العنوان", _place(contract, language)),
                    ("الطابق", unit.floor),
                    ("المساحة", unit.area_m2 and html(t"{_figure(f'{unit.area_m2:f}')} م²")),
                    ("مواقف السيارات", unit.parking_spaces),
                    ("مستودع", "نعم" if unit.has_storage else None),
                    ("المنطقة العقارية", unit.cadastral_zone),
                    ("رقم العقار", unit.parcel_number),
                    ("رقم القسم", unit.section_number),
                ]
            ),
        ),
        Clause(
            "المدة",
            html(t"""<p>من <bdi>{_day(lease.start_date)}</bdi> إلى
              <bdi>{_day(lease.end_date)}</bdi> ضمنًا.</p>{seasonal}"""),
        ),
        Clause(
            "بدل الإيجار",
            html(t"""<p>{amount(lease.rent_amount)} {every}، يُدفع مسبقًا في اليوم الأول من كل
              فترة.</p>{custom}{final}"""),
        ),
        Clause("شروط خاصة", LINES),
        Clause(
            "القانون المطبّق",
            html(t"""<p>يخضع هذا العقد للقانون رقم <bdi>159/1992</bdi> ولقانون الموجبات
              والعقود.</p>"""),
        ),
        Clause(
            "اللغة",
            html(t"""<p>حُرّر هذا العقد باللغتين العربية و{other_name}. عند الاختلاف بين النصين،
              يُعتمد النص {text}.</p>"""),
        ),
        Clause("التوقيع", _signatures("حُرّر في ", ("المؤجّر", "المستأجر"))),
    ]
