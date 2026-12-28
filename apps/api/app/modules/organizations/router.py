from http import HTTPStatus

from fastapi import APIRouter, Request

from app.core.auth import CurrentIdentity, Landlord
from app.core.database import Session
from app.modules.organizations import service
from app.modules.organizations.schemas import (
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
)

router = APIRouter(prefix="/organizations", tags=["organization"])


@router.post("", status_code=HTTPStatus.CREATED)
async def create_organization(
    data: OrganizationCreate, identity: CurrentIdentity, session: Session, request: Request
) -> OrganizationOut:
    """Sign-up: creates the organization and makes the signed-in user its landlord."""
    return await service.create(session, request, identity, data)


@router.get("/current")
async def get_organization(landlord: Landlord, session: Session) -> OrganizationOut:
    return await service.to_output(session, landlord.organization)


@router.patch("/current")
async def update_organization(
    data: OrganizationUpdate, landlord: Landlord, session: Session, request: Request
) -> OrganizationOut:
    return await service.update(session, request, landlord, data)
