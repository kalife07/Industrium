from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request

from app.core.auth import Landlord
from app.core.clock import Today
from app.core.database import Session
from app.core.storage import FileStorage
from app.modules.properties import service
from app.modules.properties.schemas import (
    PropertyCreate,
    PropertyFilters,
    PropertyGroupList,
    PropertyList,
    PropertyOut,
    PropertyUpdate,
)

router = APIRouter(tags=["properties"])


@router.get("/properties")
async def list_properties(
    filters: Annotated[PropertyFilters, Query()], landlord: Landlord, session: Session, today: Today
) -> PropertyList:
    return await service.find(session, landlord.organization.id, filters, today)


@router.post("/properties", status_code=HTTPStatus.CREATED)
async def create_property(
    data: PropertyCreate, landlord: Landlord, session: Session, request: Request, today: Today
) -> PropertyOut:
    return await service.create(session, request, landlord, data, today)


@router.get("/properties/{property_id}")
async def get_property(
    property_id: UUID, landlord: Landlord, session: Session, today: Today
) -> PropertyOut:
    return await service.get(session, landlord.organization.id, property_id, today)


@router.patch("/properties/{property_id}")
async def update_property(
    property_id: UUID,
    data: PropertyUpdate,
    landlord: Landlord,
    session: Session,
    request: Request,
    today: Today,
) -> PropertyOut:
    return await service.update(session, request, landlord, property_id, data, today)


@router.delete("/properties/{property_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_property(
    property_id: UUID,
    landlord: Landlord,
    session: Session,
    storage: FileStorage,
    request: Request,
    afterwards: BackgroundTasks,
) -> None:
    """Only when no lease, expense, ticket or document refers to it. Its utilities go with it."""
    leftovers = await service.delete(session, request, landlord, property_id)
    afterwards.add_task(storage.remove, leftovers)


@router.get("/property-groups")
async def list_property_groups(
    filters: Annotated[PropertyFilters, Query()], landlord: Landlord, session: Session, today: Today
) -> PropertyGroupList:
    """The same properties, with the units of a building shown as one entry."""
    return await service.find_groups(session, landlord.organization.id, filters, today)


@router.get("/buildings")
async def list_buildings(
    landlord: Landlord, session: Session, q: Annotated[str | None, Query(max_length=200)] = None
) -> list[str]:
    """Names already used, so the same building isn't written in two ways."""
    return await service.buildings(session, landlord.organization.id, q)
