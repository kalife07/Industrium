from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.auth import Identity, LandlordAccount
from app.core.clock import BEIRUT, today
from app.core.database import set_context
from app.core.errors import ApiError
from app.models import DocumentReading, Organization
from app.models.enums import Role
from app.modules.organizations.schemas import (
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
)


async def create(
    session: AsyncSession, request: Request, identity: Identity, data: OrganizationCreate
) -> OrganizationOut:
    await set_context(session, user_id=identity.user_id)
    try:
        organization_id: UUID | None = await session.scalar(
            select(
                func.app.create_organization(
                    data.name, data.full_name, identity.email, data.phone, data.locale.value
                )
            )
        )
    except DBAPIError as error:
        if "ACCOUNT_ALREADY_EXISTS" in str(error.orig) or "users_pkey" in str(error.orig):
            raise ApiError(
                HTTPStatus.CONFLICT, "ACCOUNT_ALREADY_EXISTS", "This login already has an account."
            ) from error
        raise
    assert organization_id is not None  # noqa: S101

    await set_context(
        session, user_id=identity.user_id, organization_id=organization_id, role=Role.LANDLORD
    )
    await audit.record(
        session,
        request,
        organization_id=organization_id,
        actor_user_id=identity.user_id,
        action="ORGANIZATION_CREATED",
        entity_type="organization",
        entity_id=organization_id,
    )
    organization = await session.get_one(Organization, organization_id)
    return await to_output(session, organization)


async def update(
    session: AsyncSession, request: Request, landlord: LandlordAccount, data: OrganizationUpdate
) -> OrganizationOut:
    organization = landlord.organization
    changes = {
        field: {"from": getattr(organization, field), "to": value}
        for field, value in data.model_dump(exclude_unset=True).items()
        if getattr(organization, field) != value
    }
    if changes:
        for field, change in changes.items():
            setattr(organization, field, change["to"])
        await session.flush()
        await session.refresh(organization)
        await audit.record(
            session,
            request,
            organization_id=organization.id,
            actor_user_id=landlord.user.id,
            action="ORGANIZATION_UPDATED",
            entity_type="organization",
            entity_id=organization.id,
            changes=changes,
        )
    return await to_output(session, organization)


async def to_output(session: AsyncSession, organization: Organization) -> OrganizationOut:
    month_start = datetime.combine(today().replace(day=1), datetime.min.time(), BEIRUT)
    readings = await session.scalar(
        select(func.count())
        .select_from(DocumentReading)
        .where(
            DocumentReading.organization_id == organization.id,
            DocumentReading.created_at >= month_start,
        )
    )
    return OrganizationOut(
        id=organization.id,
        name=organization.name,
        name_ar=organization.name_ar,
        phone=organization.phone,
        address=organization.address,
        default_locale=organization.default_locale,
        status=organization.status,
        ai_reading_enabled=organization.ai_reading_enabled,
        ai_monthly_reading_limit=organization.ai_monthly_reading_limit,
        ai_readings_this_month=readings or 0,
        created_at=organization.created_at,
        updated_at=organization.updated_at,
    )
