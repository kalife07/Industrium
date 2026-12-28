from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, Query, Request, Response

from app.core.auth import Landlord
from app.core.clock import Today
from app.core.database import Engine, Session
from app.core.errors import refused
from app.core.storage import FileStorage
from app.modules.documents.schemas import DownloadLink
from app.modules.payments import receipts, service
from app.modules.payments.schemas import (
    CreditUse,
    PaymentCreate,
    PaymentFilters,
    PaymentList,
    PaymentOut,
    PaymentPreview,
    PaymentVoid,
)
from app.pdf.printer import PdfPrinter

router = APIRouter(prefix="/payments", tags=["payments"])


@router.get("")
async def list_payments(
    filters: Annotated[PaymentFilters, Query()], landlord: Landlord, session: Session
) -> PaymentList:
    """Latest receipt first."""
    return await service.find(session, landlord.organization.id, filters)


@router.post("/preview")
async def preview_payment(
    data: PaymentCreate, landlord: Landlord, session: Session, today: Today
) -> PaymentPreview:
    """Which rent it would pay, and the conversion. Saves nothing."""
    return await service.preview(session, landlord, data, today)


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={HTTPStatus.OK: {"model": PaymentOut, "description": "Was already recorded"}},
)
async def record_payment(
    data: PaymentCreate,
    landlord: Landlord,
    session: Session,
    engine: Engine,
    storage: FileStorage,
    printer: PdfPrinter,
    request: Request,
    response: Response,
    afterwards: BackgroundTasks,
    today: Today,
    idempotency_key: Annotated[
        UUID | None, Header(description="A new UUID for each payment. Required")
    ] = None,
) -> PaymentOut:
    """Sending the same payment again with the same key returns the first one."""
    if idempotency_key is None:
        raise refused("IDEMPOTENCY_KEY_REQUIRED", "Send an Idempotency-Key header.")
    payment, is_new = await service.create(session, request, landlord, data, idempotency_key, today)
    if not is_new:
        response.status_code = HTTPStatus.OK
    afterwards.add_task(receipts.prepare, engine, storage, printer, landlord, payment.id)
    return payment


@router.get("/{payment_id}")
async def get_payment(payment_id: UUID, landlord: Landlord, session: Session) -> PaymentOut:
    return await service.get(session, landlord.organization.id, payment_id)


@router.post("/{payment_id}/allocations")
async def use_payment_credit(
    payment_id: UUID,
    data: CreditUse,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> PaymentOut:
    """Pays more rent with what is left of this payment, at its own rate."""
    return await service.use_credit(session, request, landlord, payment_id, data, today)


@router.post("/{payment_id}/void")
async def void_payment(
    payment_id: UUID,
    data: PaymentVoid,
    landlord: Landlord,
    session: Session,
    engine: Engine,
    storage: FileStorage,
    printer: PdfPrinter,
    request: Request,
    afterwards: BackgroundTasks,
) -> PaymentOut:
    """For a payment entered by mistake. Its receipt is stamped as cancelled."""
    payment = await service.void(session, request, landlord, payment_id, data)
    afterwards.add_task(receipts.prepare, engine, storage, printer, landlord, payment.id)
    return payment


@router.get("/{payment_id}/receipt")
async def get_payment_receipt(
    payment_id: UUID,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    printer: PdfPrinter,
) -> DownloadLink:
    return await receipts.link(session, storage, printer, landlord, payment_id)
