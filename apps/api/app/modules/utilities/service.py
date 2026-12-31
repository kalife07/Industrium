from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import Request
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import conflict, invalid, not_found
from app.core.pagination import fetch_page
from app.models import Property, UtilityAccount
from app.models.enums import Currency
from app.modules.properties.service import highest_number_first
from app.modules.utilities.schemas import (
    Bill,
    BillInput,
    UtilityCreate,
    UtilityFilters,
    UtilityList,
    UtilityOut,
    UtilityProperty,
    UtilityUpdate,
)

BILLS = ("water", "electricity", "tax", "maintenance")


async def find(
    session: AsyncSession, organization_id: UUID, filters: UtilityFilters
) -> UtilityList:
    query = _with_property(organization_id)
    if words := (filters.q or "").strip():
        searched = (UtilityAccount.name, Property.reference, Property.building, Property.city)
        query = query.where(or_(*(column.icontains(words, autoescape=True) for column in searched)))
    query = query.order_by(
        highest_number_first(func.coalesce(UtilityAccount.name, Property.reference)),
        UtilityAccount.created_at.desc(),
        UtilityAccount.id,
    )
    rows, meta = await fetch_page(session, query, filters)
    return UtilityList(data=[_output(*row) for row in rows], meta=meta)


async def get(session: AsyncSession, organization_id: UUID, utility_id: UUID) -> UtilityOut:
    query = _with_property(organization_id).where(UtilityAccount.id == utility_id)
    row = (await session.execute(query)).one_or_none()
    if row is None:
        raise not_found()
    return _output(*row)


async def create(
    session: AsyncSession, request: Request, landlord: LandlordAccount, data: UtilityCreate
) -> UtilityOut:
    account = UtilityAccount(id=uuid4(), organization_id=landlord.organization.id, name=data.name)
    session.add(account)
    await session.flush()
    await _record(session, request, landlord, "UTILITY_CREATED", account.id)
    return await get(session, landlord.organization.id, account.id)


async def update(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    utility_id: UUID,
    data: UtilityUpdate,
) -> UtilityOut:
    account = await _lock(session, landlord.organization.id, utility_id)
    if "name" in data.model_fields_set and account.property_id:
        raise conflict("UTILITY_OF_A_PROPERTY", "The name comes from the property.")
    changes = audit.apply_changes(account, data, skip=BILLS)
    for name in BILLS:
        if name not in data.model_fields_set:
            continue
        before, after = _bill(account, name), getattr(data, name)
        _set_bill(account, name, after)
        if before != (now := _bill(account, name)):
            changes[name] = {"from": _logged(before), "to": _logged(now)}
    if changes:
        await session.flush()
        await session.refresh(account)
        await _record(session, request, landlord, "UTILITY_UPDATED", account.id, changes)
    return await get(session, landlord.organization.id, account.id)


async def delete(
    session: AsyncSession, request: Request, landlord: LandlordAccount, utility_id: UUID
) -> None:
    account = await _lock(session, landlord.organization.id, utility_id)
    if account.property_id:
        raise conflict("UTILITY_OF_A_PROPERTY", "It is deleted together with the property.")
    await session.execute(sa.delete(UtilityAccount).where(UtilityAccount.id == account.id))
    await _record(session, request, landlord, "UTILITY_DELETED", utility_id)


async def _lock(session: AsyncSession, organization_id: UUID, utility_id: UUID) -> UtilityAccount:
    account: UtilityAccount | None = await session.scalar(
        select(UtilityAccount)
        .where(UtilityAccount.organization_id == organization_id, UtilityAccount.id == utility_id)
        .with_for_update()
    )
    if account is None:
        raise not_found()
    return account


def _with_property(organization_id: UUID) -> Select[UtilityAccount, Property | None]:
    return (
        select(UtilityAccount, Property)
        .outerjoin(Property, Property.id == UtilityAccount.property_id)
        .where(UtilityAccount.organization_id == organization_id)
    )


def _output(account: UtilityAccount, unit: Property | None) -> UtilityOut:
    return UtilityOut(
        id=account.id,
        name=account.name,
        property=UtilityProperty.model_validate(unit) if unit else None,
        water=_bill(account, "water"),
        electricity=_bill(account, "electricity"),
        tax=_bill(account, "tax"),
        maintenance=_bill(account, "maintenance"),
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def _bill(account: UtilityAccount, name: str) -> Bill | None:
    amount = getattr(account, f"{name}_amount")
    if amount is None:
        return None
    return Bill(amount=amount, currency=getattr(account, f"{name}_currency"))


def _set_bill(account: UtilityAccount, name: str, bill: BillInput | None) -> None:
    if bill and bill.currency is Currency.LBP and bill.amount % 1:
        raise invalid(f"{name}.amount", "LBP_WITH_DECIMALS")
    setattr(account, f"{name}_amount", bill and bill.amount)
    setattr(account, f"{name}_currency", bill and bill.currency)


def _logged(bill: Bill | None) -> dict[str, Any] | None:
    return bill.model_dump(mode="json") if bill else None


async def _record(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    action: str,
    utility_id: UUID,
    changes: dict[str, Any] | None = None,
) -> None:
    await audit.record(
        session,
        request,
        organization_id=landlord.organization.id,
        actor_user_id=landlord.user.id,
        action=action,
        entity_type="utility_account",
        entity_id=utility_id,
        changes=changes,
    )
