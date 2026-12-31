from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.core.auth import Landlord
from app.core.database import Session
from app.modules.utilities import service
from app.modules.utilities.schemas import (
    UtilityCreate,
    UtilityFilters,
    UtilityList,
    UtilityOut,
    UtilityUpdate,
)

router = APIRouter(prefix="/utilities", tags=["utilities"])


@router.get("")
async def list_utilities(
    filters: Annotated[UtilityFilters, Query()], landlord: Landlord, session: Session
) -> UtilityList:
    """Every property has one, from the moment it is created."""
    return await service.find(session, landlord.organization.id, filters)


@router.post("", status_code=HTTPStatus.CREATED)
async def create_utility(
    data: UtilityCreate, landlord: Landlord, session: Session, request: Request
) -> UtilityOut:
    """For a place that isn't one of the properties. It appears nowhere else."""
    return await service.create(session, request, landlord, data)


@router.get("/{utility_id}")
async def get_utility(utility_id: UUID, landlord: Landlord, session: Session) -> UtilityOut:
    return await service.get(session, landlord.organization.id, utility_id)


@router.patch("/{utility_id}")
async def update_utility(
    utility_id: UUID, data: UtilityUpdate, landlord: Landlord, session: Session, request: Request
) -> UtilityOut:
    """A new amount replaces the one before."""
    return await service.update(session, request, landlord, utility_id, data)


@router.delete("/{utility_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_utility(
    utility_id: UUID, landlord: Landlord, session: Session, request: Request
) -> None:
    """Only one that was added by hand. That of a property is deleted with the property."""
    await service.delete(session, request, landlord, utility_id)
