"""What a receipt says is kept with its payment, and the PDF is made only from that."""

import logging
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.auth import LandlordAccount
from app.core.clock import BEIRUT
from app.core.database import set_context
from app.core.errors import not_found
from app.core.storage import Storage
from app.models import Document, Organization, Payment, Property, Tenant
from app.models.enums import DocumentType, Locale
from app.modules.documents.schemas import DownloadLink
from app.modules.documents.service import DOWNLOAD_LINK, save_generated
from app.pdf.markup import Html
from app.pdf.printer import Printer
from app.pdf.templates import receipt_v1
from app.pdf.templates.receipt_v1 import PaidPeriod, Party, Receipt, Unit

logger = logging.getLogger(__name__)


def compose(
    payment: Payment,
    organization: Organization,
    unit: Property,
    tenant: Tenant,
    periods: Iterable[PaidPeriod],
    credit: Decimal,
    locale: Locale | None,
) -> Receipt:
    periods = list(periods)
    converted = any(period.currency is not payment.currency for period in periods)
    owner = Party(name=unit.owner_name, name_ar=unit.owner_name_ar) if unit.owner_name else None
    return Receipt(
        locale=locale or organization.default_locale,
        number=payment.receipt_number,
        issuer=Party(name=organization.name, name_ar=organization.name_ar),
        issuer_phone=organization.phone,
        issuer_address=organization.address,
        owner=owner,
        tenant=Party(name=tenant.full_name, name_ar=tenant.full_name_ar),
        unit=Unit.model_validate(unit, from_attributes=True),
        received_on=payment.received_on,
        amount=payment.amount,
        currency=payment.currency,
        method=payment.method,
        reference=payment.reference,
        exchange_rate=payment.exchange_rate if converted else None,
        periods=periods,
        credit=credit,
    )


async def link(
    session: AsyncSession,
    storage: Storage,
    printer: Printer,
    landlord: LandlordAccount,
    payment_id: UUID,
) -> DownloadLink:
    """Makes the PDF first if it isn't there yet."""
    payment = await _find(session, landlord.organization.id, payment_id)
    if payment is None:
        raise not_found()
    path = await _path(session, payment)
    links = await storage.links([path] if path else [], DOWNLOAD_LINK)
    if path not in links:
        await _save(session, storage, landlord, payment, await printer.pdf(_page(payment)))
        path = await _path(session, payment)
        links = await storage.links([path] if path else [], DOWNLOAD_LINK)
    return DownloadLink(url=links[path or ""], expires_at=datetime.now(UTC) + DOWNLOAD_LINK)


async def prepare(
    engine: AsyncEngine,
    storage: Storage,
    printer: Printer,
    landlord: LandlordAccount,
    payment_id: UUID,
) -> None:
    """Runs after the answer was sent. If it fails, the PDF is made when someone opens it.

    No connection is held while printing: many payments at once would use them all up.
    """
    try:
        async with _session(engine, landlord) as session:
            payment = await _find(session, landlord.organization.id, payment_id)
            if payment is None or await _path(session, payment):
                return
        pdf = await printer.pdf(_page(payment))
        async with _session(engine, landlord) as session:
            if not await _path(session, payment):
                await _save(session, storage, landlord, payment, pdf)
    except Exception as error:  # the payment itself is saved
        # Without the details, which could quote the receipt.
        logger.error("Receipt of payment %s not made: %s", payment_id, type(error).__name__)


@asynccontextmanager
async def _session(engine: AsyncEngine, landlord: LandlordAccount) -> AsyncIterator[AsyncSession]:
    """With the same rights as the request that was answered."""
    async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
        await set_context(
            session,
            user_id=landlord.user.id,
            organization_id=landlord.organization.id,
            role=landlord.user.role,
        )
        yield session


async def _find(session: AsyncSession, organization_id: UUID, payment_id: UUID) -> Payment | None:
    payment: Payment | None = await session.scalar(
        select(Payment).where(Payment.organization_id == organization_id, Payment.id == payment_id)
    )
    return payment


def _page(payment: Payment) -> Html:
    voided = (
        receipt_v1.Voided(
            on=payment.voided_at.astimezone(BEIRUT).date(), reason=payment.void_reason or ""
        )
        if payment.voided_at
        else None
    )
    return receipt_v1.render(Receipt.model_validate(payment.receipt_snapshot["receipt"]), voided)


def _file_name(payment: Payment) -> str:
    """A voided payment gets a second, stamped file, so its name says which one it is."""
    return f"receipt-{payment.receipt_number}{'-void' if payment.voided_at else ''}.pdf"


async def _path(session: AsyncSession, payment: Payment) -> str | None:
    path: str | None = await session.scalar(
        select(Document.storage_path)
        .where(
            Document.organization_id == payment.organization_id,
            Document.payment_id == payment.id,
            Document.type == DocumentType.RECEIPT,
            Document.file_name == _file_name(payment),
        )
        .order_by(Document.created_at.desc(), Document.id)
        .limit(1)
    )
    return path


async def _save(
    session: AsyncSession,
    storage: Storage,
    landlord: LandlordAccount,
    payment: Payment,
    pdf: bytes,
) -> None:
    await save_generated(
        session,
        storage,
        landlord,
        DocumentType.RECEIPT,
        _file_name(payment),
        pdf,
        payment_id=payment.id,
    )
