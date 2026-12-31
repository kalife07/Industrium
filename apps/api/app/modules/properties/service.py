from collections.abc import Sequence
from datetime import date
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import Request
from sqlalchemy import Select, String, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import ApiError, not_found
from app.core.pagination import fetch_page
from app.models import Lease, Property, Tenant
from app.models.enums import LeaseStatus, PropertyStatus
from app.modules.documents.service import drop_unfinished
from app.modules.properties.schemas import (
    BuildingSummary,
    CurrentLease,
    PropertyCreate,
    PropertyFilters,
    PropertyGroup,
    PropertyGroupList,
    PropertyList,
    PropertyOut,
    PropertyUpdate,
)

MOST_BUILDINGS = 200
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"


async def find(
    session: AsyncSession, organization_id: UUID, filters: PropertyFilters, today: date
) -> PropertyList:
    query = _filtered(_with_lease(organization_id, today), filters)
    # Inside a building, codes without a number in front go by code: A2 comes before A10.
    by_code = (func.length(Property.reference), Property.reference) if filters.building else ()
    query = query.order_by(
        _highest_number_first(Property.reference),
        *by_code,
        Property.created_at.desc(),
        Property.id,
    )
    rows, meta = await fetch_page(session, query, filters)
    return PropertyList(data=[_output(*row) for row in rows], meta=meta)


async def find_groups(
    session: AsyncSession, organization_id: UUID, filters: PropertyFilters, today: date
) -> PropertyGroupList:
    """Only units that match the filters count, so a building with one match shows as that unit."""
    units = select(Property).where(Property.organization_id == organization_id)
    unit = aliased(Property, _filtered(units, filters).subquery())
    alone = sa.case((unit.building.is_(None), unit.id))  # no building: a group of its own

    def having(status: PropertyStatus) -> sa.ColumnElement[int]:
        return func.count().filter(unit.status == status)

    first_id = func.min(sa.cast(unit.id, String))
    # The name on the card: the code of a single unit, otherwise the building.
    title = sa.case((func.count() == 1, func.min(unit.reference)), else_=unit.building)
    query = (
        select(
            unit.building,
            unit.caza,
            unit.city,
            func.count(),
            having(PropertyStatus.RENTED),
            having(PropertyStatus.VACANT),
            having(PropertyStatus.UNDER_RENOVATION),
            first_id,
        )
        .group_by(unit.building, unit.caza, unit.city, alone)
        .order_by(_highest_number_first(title), func.max(unit.created_at).desc(), first_id)
    )
    rows, meta = await fetch_page(session, query, filters)
    single = await _by_id(
        session, organization_id, [UUID(row[-1]) for row in rows if row[3] == 1], today
    )
    groups = []
    for name, caza, city, count, rented, vacant, renovated, id in rows:
        if count == 1:
            groups.append(PropertyGroup(property=single[UUID(id)]))
            continue
        summary = BuildingSummary(
            name=name,
            caza=caza,
            city=city,
            units=count,
            rented=rented,
            vacant=vacant,
            under_renovation=renovated,
        )
        groups.append(PropertyGroup(building=summary))
    return PropertyGroupList(data=groups, meta=meta)


def _highest_number_first(name: sa.SQLColumnExpression[Any]) -> sa.ColumnElement[Any]:
    """By the number a name starts with: 101 before 20 before 3. Names without one come last."""
    digits = func.substring(func.translate(name, ARABIC_DIGITS, "0123456789"), "^[0-9]+")
    return sa.cast(digits, sa.Numeric).desc().nulls_last()


async def _by_id(
    session: AsyncSession, organization_id: UUID, ids: Sequence[UUID], today: date
) -> dict[UUID, PropertyOut]:
    rows = await session.execute(_with_lease(organization_id, today).where(Property.id.in_(ids)))
    return {row[0].id: _output(*row) for row in rows}


def _filtered[*Ts](query: Select[*Ts], filters: PropertyFilters) -> Select[*Ts]:
    for column, value in (
        (Property.status, filters.status),
        (Property.type, filters.type),
        (Property.caza, filters.caza),
        (Property.building, filters.building),
        (Property.city, filters.city),
    ):
        if value:
            query = query.where(column == value)
    if words := (filters.q or "").strip():
        searched = (
            Property.reference,
            Property.building,
            Property.city,
            Property.owner_name,
            Property.owner_name_ar,
        )
        query = query.where(or_(*(column.icontains(words, autoescape=True) for column in searched)))
    return query


async def get(
    session: AsyncSession, organization_id: UUID, property_id: UUID, today: date
) -> PropertyOut:
    query = _with_lease(organization_id, today).where(Property.id == property_id)
    row = (await session.execute(query)).one_or_none()
    if row is None:
        raise not_found()
    return _output(*row)


async def create(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    data: PropertyCreate,
    today: date,
) -> PropertyOut:
    unit = Property(id=uuid4(), organization_id=landlord.organization.id, **data.model_dump())
    session.add(unit)
    await _save(session)
    await _record(session, request, landlord, "PROPERTY_CREATED", unit.id)
    return await get(session, landlord.organization.id, unit.id, today)


async def update(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    property_id: UUID,
    data: PropertyUpdate,
    today: date,
) -> PropertyOut:
    unit = await lock(session, landlord.organization.id, property_id)
    if "status" in data.model_fields_set and await _is_leased(session, unit.id, today):
        raise ApiError(
            HTTPStatus.CONFLICT,
            "PROPERTY_HAS_ACTIVE_LEASE",
            "The status comes from the lease while the property is rented.",
        )
    changes = audit.apply_changes(unit, data)
    if changes:
        await _save(session)
        await session.refresh(unit)
        await _record(session, request, landlord, "PROPERTY_UPDATED", unit.id, changes)
    return await get(session, landlord.organization.id, unit.id, today)


async def delete(
    session: AsyncSession, request: Request, landlord: LandlordAccount, property_id: UUID
) -> list[str]:
    """Returns the paths of files that nothing refers to any more."""
    unit = await lock(session, landlord.organization.id, property_id)
    leftovers = await drop_unfinished(session, unit.id)
    try:
        await session.execute(sa.delete(Property).where(Property.id == unit.id))
    except IntegrityError as error:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "PROPERTY_IN_USE",
            "A lease, expense, ticket or document refers to this property.",
        ) from error
    await _record(session, request, landlord, "PROPERTY_DELETED", property_id)
    return leftovers


async def buildings(session: AsyncSession, organization_id: UUID, q: str | None) -> list[str]:
    query = select(Property.building).where(
        Property.organization_id == organization_id, Property.building.is_not(None)
    )
    if words := (q or "").strip():
        query = query.where(Property.building.icontains(words, autoescape=True))
    names = await session.scalars(
        query.distinct().order_by(Property.building).limit(MOST_BUILDINGS)
    )
    return [name for name in names if name is not None]


async def lock(session: AsyncSession, organization_id: UUID, property_id: UUID) -> Property:
    """The property, kept unchanged by others until this request ends."""
    unit: Property | None = await session.scalar(
        select(Property)
        .where(Property.organization_id == organization_id, Property.id == property_id)
        .with_for_update()
    )
    if unit is None:
        raise not_found()
    return unit


def _current_lease(today: date) -> sa.ScalarSelect[UUID]:
    """The active lease that has started, even past its agreed end. See database.md, section 7.

    On the day a renewal starts there can be two for a moment: the newer one counts.
    """
    lease = aliased(Lease)
    return (
        select(lease.id)
        .where(
            lease.property_id == Property.id,
            lease.status == LeaseStatus.ACTIVE,
            lease.start_date <= today,
        )
        .order_by(lease.start_date.desc())
        .limit(1)
        .correlate(Property)
        .scalar_subquery()
    )


async def _is_leased(session: AsyncSession, property_id: UUID, today: date) -> bool:
    lease_id: UUID | None = await session.scalar(
        select(_current_lease(today).label("id")).where(Property.id == property_id)
    )
    return lease_id is not None


def _with_lease(
    organization_id: UUID, today: date
) -> Select[Property, Lease | None, Tenant | None]:
    return (
        select(Property, Lease, Tenant)
        .select_from(Property)
        .outerjoin(Lease, Lease.id == _current_lease(today))
        .outerjoin(Tenant, Tenant.id == Lease.tenant_id)
        .where(Property.organization_id == organization_id)
    )


def _output(unit: Property, lease: Lease | None, tenant: Tenant | None) -> PropertyOut:
    output = PropertyOut.model_validate(unit)
    if lease and tenant:
        output.current_lease = CurrentLease(
            id=lease.id,
            tenant_id=tenant.id,
            tenant_name=tenant.full_name,
            end_date=lease.end_date,
        )
    return output


async def _save(session: AsyncSession) -> None:
    try:
        await session.flush()
    except IntegrityError as error:
        if "properties_organization_id_reference_key" in str(error.orig):
            raise ApiError(
                HTTPStatus.CONFLICT, "REFERENCE_ALREADY_USED", "Another property has this code."
            ) from error
        raise


async def _record(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    action: str,
    property_id: UUID,
    changes: dict[str, object] | None = None,
) -> None:
    await audit.record(
        session,
        request,
        organization_id=landlord.organization.id,
        actor_user_id=landlord.user.id,
        action=action,
        entity_type="property",
        entity_id=property_id,
        changes=changes,
    )
