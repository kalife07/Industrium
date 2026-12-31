from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.core.auth import Landlord
from app.core.clock import Today
from app.core.database import Session
from app.core.pagination import PageRequest
from app.core.storage import FileStorage
from app.modules.documents.schemas import DocumentOut
from app.modules.leases import service
from app.modules.leases.schemas import (
    ContractRequest,
    LeaseActivate,
    LeaseCancel,
    LeaseCreate,
    LeaseEnd,
    LeaseFilters,
    LeaseList,
    LeaseOut,
    LeaseRenew,
    LeaseTerminate,
    LeaseUpdate,
    RentChange,
    RentChargeList,
    ScheduleFilters,
    SchedulePreview,
)
from app.pdf.printer import PdfPrinter

router = APIRouter(prefix="/leases", tags=["leases"])


@router.get("")
async def list_leases(
    filters: Annotated[LeaseFilters, Query()], landlord: Landlord, session: Session, today: Today
) -> LeaseList:
    return await service.find(session, landlord.organization.id, filters, today)


@router.post("", status_code=HTTPStatus.CREATED)
async def create_lease(
    data: LeaseCreate, landlord: Landlord, session: Session, request: Request, today: Today
) -> LeaseOut:
    """A draft. Nothing is owed until it is activated."""
    return await service.create(session, request, landlord, data, today)


@router.get("/{lease_id}")
async def get_lease(lease_id: UUID, landlord: Landlord, session: Session, today: Today) -> LeaseOut:
    return await service.get(session, landlord.organization.id, lease_id, today)


@router.patch("/{lease_id}")
async def update_lease(
    lease_id: UUID,
    data: LeaseUpdate,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    """Drafts only, except for the notes. When something printed on the contract changes, it no
    longer counts and must be made again."""
    return await service.update(session, request, landlord, lease_id, data, today)


@router.get("/{lease_id}/schedule-preview")
async def preview_lease_schedule(
    lease_id: UUID,
    filters: Annotated[ScheduleFilters, Query()],
    landlord: Landlord,
    session: Session,
) -> SchedulePreview:
    """The charges that activating this draft would create."""
    return await service.preview_schedule(session, landlord.organization.id, lease_id, filters)


@router.post("/{lease_id}/activate")
async def activate_lease(
    lease_id: UUID,
    data: LeaseActivate,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    return await service.activate(session, request, landlord, lease_id, data, today)


@router.post("/{lease_id}/renew", status_code=HTTPStatus.CREATED)
async def renew_lease(
    lease_id: UUID,
    data: LeaseRenew,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    """Returns the new draft. The old lease stays as it is until the new one starts."""
    return await service.renew(session, request, landlord, lease_id, data, today)


@router.post("/{lease_id}/change-rent")
async def change_lease_rent(
    lease_id: UUID,
    data: RentChange,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    """For an active lease, when the tenant agreed. Only periods that haven't started or been
    paid."""
    return await service.change_rent(session, request, landlord, lease_id, data, today)


@router.post("/{lease_id}/end")
async def end_lease(
    lease_id: UUID,
    data: LeaseEnd,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    """At or after the agreed end."""
    return await service.end(session, request, landlord, lease_id, data, today)


@router.post("/{lease_id}/terminate")
async def terminate_lease(
    lease_id: UUID,
    data: LeaseTerminate,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    """Before the agreed end. Rent for periods that hadn't started yet is voided."""
    return await service.terminate(session, request, landlord, lease_id, data, today)


@router.post("/{lease_id}/cancel")
async def cancel_lease(
    lease_id: UUID,
    data: LeaseCancel,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> LeaseOut:
    """For a lease entered by mistake, or one that never took effect."""
    return await service.cancel(session, request, landlord, lease_id, data, today)


@router.post("/{lease_id}/contract", status_code=HTTPStatus.CREATED)
async def create_lease_contract(
    lease_id: UUID,
    data: ContractRequest,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    printer: PdfPrinter,
    request: Request,
) -> DocumentOut:
    """The bilingual PDF. Its template is a draft until a lawyer has approved the wording."""
    return await service.make_contract(session, storage, printer, request, landlord, lease_id, data)


@router.get("/{lease_id}/rent-charges")
async def list_rent_charges(
    lease_id: UUID,
    page: Annotated[PageRequest, Query()],
    landlord: Landlord,
    session: Session,
    today: Today,
) -> RentChargeList:
    """In order, including voided ones."""
    return await service.rent_charges(session, landlord.organization.id, lease_id, page, today)
