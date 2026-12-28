from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import ApiError, not_found
from app.core.pagination import fetch_page
from app.models import Lease, Property, Tenant
from app.models.enums import Currency, LeaseStatus
from app.models.views import payment_balances, rent_charge_balances
from app.modules.documents.service import drop_of_tenant
from app.modules.tenants.schemas import (
    Balance,
    LeasedProperty,
    TenantCreate,
    TenantDetails,
    TenantFilters,
    TenantLease,
    TenantList,
    TenantOut,
    TenantProfile,
    TenantUpdate,
)

ZERO = Decimal("0.00")
MASK = "•••"


async def find(
    session: AsyncSession, organization_id: UUID, filters: TenantFilters, today: date
) -> TenantList:
    query = select(Tenant).where(
        Tenant.organization_id == organization_id,
        Tenant.archived_at.is_not(None) if filters.archived else Tenant.archived_at.is_(None),
    )
    if words := (filters.q or "").strip():
        matches = [
            Tenant.full_name.icontains(words, autoescape=True),
            Tenant.full_name_ar.icontains(words, autoescape=True),
        ]
        if digits := _phone_digits(words):
            matches.append(Tenant.phone.contains(digits))
        query = query.where(or_(*matches))
    rows, meta = await fetch_page(
        session, query.order_by(func.lower(Tenant.full_name), Tenant.id), filters
    )
    tenants = [row[0] for row in rows]
    leases = await _current_leases(session, [tenant.id for tenant in tenants], today)
    data = [TenantOut(**_profile(tenant), current_leases=leases[tenant.id]) for tenant in tenants]
    for output in data:
        output.id_document_number = _masked(output.id_document_number)
    return TenantList(data=data, meta=meta)


def _profile(tenant: Tenant) -> dict[str, Any]:
    return TenantProfile.model_validate(tenant).model_dump()


def _phone_digits(words: str) -> str:
    """ "03/123 456" and "00961 3 123 456" → what the stored "+9613123456" contains."""
    if not all(letter.isdecimal() or letter in " +-/.()" for letter in words):
        return ""
    return "".join(str(int(letter)) for letter in words if letter.isdecimal()).lstrip("0")


def _masked(number: str | None) -> str | None:
    """The last four characters, or fewer when that would show most of a short number."""
    if number is None:
        return None
    return MASK + number[len(number) - min(4, len(number) // 2) :]


async def get(
    session: AsyncSession, organization_id: UUID, tenant_id: UUID, today: date
) -> TenantDetails:
    tenant = await _get(session, organization_id, tenant_id)
    leases = await _current_leases(session, [tenant.id], today)
    has_leases = await session.scalar(select(select(Lease).where(_is_theirs(tenant)).exists()))
    return TenantDetails(
        **_profile(tenant),
        current_leases=leases[tenant.id],
        has_leases=bool(has_leases),
        balances=await _balances(session, tenant, today),
    )


async def create(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    data: TenantCreate,
    today: date,
) -> TenantDetails:
    tenant = Tenant(id=uuid4(), organization_id=landlord.organization.id, **data.model_dump())
    session.add(tenant)
    await session.flush()
    await _record(session, request, landlord, "TENANT_CREATED", tenant.id)
    return await get(session, landlord.organization.id, tenant.id, today)


async def update(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    tenant_id: UUID,
    data: TenantUpdate,
    today: date,
) -> TenantDetails:
    tenant = await _get(session, landlord.organization.id, tenant_id, lock=True)
    changes = audit.apply_changes(tenant, data, secret={"id_document_number"})
    if changes:
        await _save(session, tenant)
        await _record(session, request, landlord, "TENANT_UPDATED", tenant.id, changes)
    return await get(session, landlord.organization.id, tenant.id, today)


async def delete(
    session: AsyncSession, request: Request, landlord: LandlordAccount, tenant_id: UUID
) -> list[str]:
    """With the copies of their ID. Returns the paths of the files to remove from storage."""
    tenant = await _get(session, landlord.organization.id, tenant_id, lock=True)
    paths = await drop_of_tenant(session, tenant.id)
    try:
        await session.execute(sa.delete(Tenant).where(Tenant.id == tenant.id))
    except IntegrityError as error:  # undoes the whole request, so the files stay too
        raise ApiError(
            HTTPStatus.CONFLICT, "TENANT_IN_USE", "This tenant has a lease. Archive them instead."
        ) from error
    await _record(session, request, landlord, "TENANT_DELETED", tenant_id)
    return paths


async def archive(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    tenant_id: UUID,
    today: date,
) -> TenantDetails:
    tenant = await _get(session, landlord.organization.id, tenant_id, lock=True)
    if tenant.archived_at is None:
        active = select(Lease).where(_is_theirs(tenant), Lease.status == LeaseStatus.ACTIVE)
        if await session.scalar(select(active.exists())):
            raise ApiError(HTTPStatus.CONFLICT, "TENANT_HAS_ACTIVE_LEASE", "End their lease first.")
        tenant.archived_at = datetime.now(UTC)
        await _save(session, tenant)
        await _record(session, request, landlord, "TENANT_ARCHIVED", tenant.id)
    return await get(session, landlord.organization.id, tenant.id, today)


async def restore(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    tenant_id: UUID,
    today: date,
) -> TenantDetails:
    tenant = await _get(session, landlord.organization.id, tenant_id, lock=True)
    if tenant.archived_at is not None:
        tenant.archived_at = None
        await _save(session, tenant)
        await _record(session, request, landlord, "TENANT_RESTORED", tenant.id)
    return await get(session, landlord.organization.id, tenant.id, today)


async def _get(
    session: AsyncSession, organization_id: UUID, tenant_id: UUID, *, lock: bool = False
) -> Tenant:
    """`lock` also keeps a new lease from being linked to them until this request ends."""
    query = select(Tenant).where(Tenant.organization_id == organization_id, Tenant.id == tenant_id)
    tenant: Tenant | None = await session.scalar(query.with_for_update() if lock else query)
    if tenant is None:
        raise not_found()
    return tenant


async def _save(session: AsyncSession, tenant: Tenant) -> None:
    await session.flush()
    await session.refresh(tenant)  # the database sets updated_at


def _is_theirs(tenant: Tenant) -> sa.ColumnElement[bool]:
    return sa.and_(Lease.organization_id == tenant.organization_id, Lease.tenant_id == tenant.id)


async def _current_leases(
    session: AsyncSession, tenant_ids: Sequence[UUID], today: date
) -> defaultdict[UUID, list[TenantLease]]:
    """Active leases that have started, even past their agreed end. One per property: on the day
    a renewal starts there can be two for a moment, and the newer one counts."""
    rows = await session.execute(
        select(Lease, Property)
        .join(Property, Property.id == Lease.property_id)
        .where(
            Lease.tenant_id.in_(tenant_ids),
            Lease.status == LeaseStatus.ACTIVE,
            Lease.start_date <= today,
        )
        .ext(distinct_on(Lease.property_id))
        .order_by(Lease.property_id, Lease.start_date.desc())
    )
    leases = defaultdict(list)
    for lease, unit in sorted(rows, key=lambda row: (row[0].end_date, row[0].id)):
        leases[lease.tenant_id].append(
            TenantLease(
                id=lease.id,
                end_date=lease.end_date,
                property=LeasedProperty.model_validate(unit),
            )
        )
    return leases


async def _balances(session: AsyncSession, tenant: Tenant, today: date) -> list[Balance]:
    owed, paid = rent_charge_balances.c, payment_balances.c
    charges = await session.execute(
        select(
            owed.currency,
            func.sum(owed.outstanding_amount),
            func.coalesce(func.sum(owed.outstanding_amount).filter(owed.due_date < today), ZERO),
        )
        .join(Lease, Lease.id == owed.lease_id)
        .where(_is_theirs(tenant), owed.due_date <= today)
        .group_by(owed.currency)
    )
    payments = await session.execute(
        select(paid.currency, func.sum(paid.credit_amount))
        .where(paid.organization_id == tenant.organization_id, paid.tenant_id == tenant.id)
        .group_by(paid.currency)
    )
    due = {currency: (outstanding, overdue) for currency, outstanding, overdue in charges}
    credit = {currency: amount for currency, amount in payments}
    result = []
    for currency in Currency:  # both currencies are always listed, and never added together
        outstanding, overdue = due.get(currency, (ZERO, ZERO))
        result.append(
            Balance(
                currency=currency,
                outstanding=outstanding,
                overdue=overdue,
                credit=credit.get(currency, ZERO),
            )
        )
    return result


async def _record(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    action: str,
    tenant_id: UUID,
    changes: dict[str, object] | None = None,
) -> None:
    await audit.record(
        session,
        request,
        organization_id=landlord.organization.id,
        actor_user_id=landlord.user.id,
        action=action,
        entity_type="tenant",
        entity_id=tenant_id,
        changes=changes,
    )
