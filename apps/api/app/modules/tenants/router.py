from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request

from app.core.auth import Landlord
from app.core.clock import Today
from app.core.database import Session
from app.core.storage import FileStorage
from app.modules.tenants import service
from app.modules.tenants.schemas import (
    TenantCreate,
    TenantDetails,
    TenantFilters,
    TenantList,
    TenantUpdate,
)

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.get("")
async def list_tenants(
    filters: Annotated[TenantFilters, Query()], landlord: Landlord, session: Session, today: Today
) -> TenantList:
    return await service.find(session, landlord.organization.id, filters, today)


@router.post("", status_code=HTTPStatus.CREATED)
async def create_tenant(
    data: TenantCreate, landlord: Landlord, session: Session, request: Request, today: Today
) -> TenantDetails:
    return await service.create(session, request, landlord, data, today)


@router.get("/{tenant_id}")
async def get_tenant(
    tenant_id: UUID, landlord: Landlord, session: Session, today: Today
) -> TenantDetails:
    return await service.get(session, landlord.organization.id, tenant_id, today)


@router.patch("/{tenant_id}")
async def update_tenant(
    tenant_id: UUID,
    data: TenantUpdate,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> TenantDetails:
    return await service.update(session, request, landlord, tenant_id, data, today)


@router.delete("/{tenant_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_tenant(
    tenant_id: UUID,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    request: Request,
    afterwards: BackgroundTasks,
) -> None:
    """Only a tenant who never had a lease. The copies of their ID are deleted too."""
    paths = await service.delete(session, request, landlord, tenant_id)
    afterwards.add_task(storage.remove, paths)


@router.post("/{tenant_id}/archive")
async def archive_tenant(
    tenant_id: UUID, landlord: Landlord, session: Session, request: Request, today: Today
) -> TenantDetails:
    """Hides the tenant from the list. Their leases and receipts are kept."""
    return await service.archive(session, request, landlord, tenant_id, today)


@router.post("/{tenant_id}/restore")
async def restore_tenant(
    tenant_id: UUID, landlord: Landlord, session: Session, request: Request, today: Today
) -> TenantDetails:
    return await service.restore(session, request, landlord, tenant_id, today)
