from datetime import date
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID, uuid4

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import ApiError, conflict
from app.core.pagination import PageRequest, fetch_page
from app.models import ExchangeRate
from app.modules.exchange_rates.schemas import (
    ExchangeRateCreate,
    ExchangeRateList,
    ExchangeRateOut,
)

USUAL_DIFFERENCE = Decimal("0.20")
LATEST_FIRST = (
    ExchangeRate.effective_date.desc(),
    ExchangeRate.created_at.desc(),
    ExchangeRate.id,
)


async def rate_on(session: AsyncSession, organization_id: UUID, day: date) -> ExchangeRate | None:
    rate: ExchangeRate | None = await session.scalar(
        select(ExchangeRate)
        .where(ExchangeRate.organization_id == organization_id, ExchangeRate.effective_date <= day)
        .order_by(*LATEST_FIRST)
        .limit(1)
    )
    return rate


async def refuse_unusual(
    session: AsyncSession, organization_id: UUID, rate: Decimal, day: date, today: date
) -> None:
    """8,950 instead of 89,500 would make a wrong receipt, so such a rate must be confirmed."""
    usual = await rate_on(session, organization_id, day)
    usual = usual or await rate_on(session, organization_id, today)
    if usual and abs(rate - usual.rate) > usual.rate * USUAL_DIFFERENCE:
        raise conflict(
            "RATE_CONFIRMATION_REQUIRED",
            "This rate is more than 20% away from the usual one. Confirm it.",
            currentRate=str(usual.rate),
        )


async def find(session: AsyncSession, organization_id: UUID, page: PageRequest) -> ExchangeRateList:
    query = select(ExchangeRate).where(ExchangeRate.organization_id == organization_id)
    rows, meta = await fetch_page(session, query.order_by(*LATEST_FIRST), page)
    return ExchangeRateList(
        data=[ExchangeRateOut.model_validate(row[0]) for row in rows], meta=meta
    )


async def current(session: AsyncSession, organization_id: UUID, day: date) -> ExchangeRateOut:
    rate = await rate_on(session, organization_id, day)
    if rate is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "EXCHANGE_RATE_NOT_SET", "No rate applies yet.")
    return ExchangeRateOut.model_validate(rate)


async def create(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    data: ExchangeRateCreate,
    today: date,
) -> ExchangeRateOut:
    organization_id = landlord.organization.id
    day = data.effective_date or today
    if not data.confirm_rate:
        await refuse_unusual(session, organization_id, data.rate, day, today)
    rate = ExchangeRate(
        id=uuid4(),
        organization_id=organization_id,
        rate=data.rate,
        effective_date=day,
        set_by_user_id=landlord.user.id,
    )
    session.add(rate)
    await session.flush()
    await session.refresh(rate)
    await audit.record(
        session,
        request,
        organization_id=organization_id,
        actor_user_id=landlord.user.id,
        action="EXCHANGE_RATE_SET",
        entity_type="exchange_rate",
        entity_id=rate.id,
        changes={"rate": str(rate.rate), "effective_date": day.isoformat()},
    )
    return ExchangeRateOut.model_validate(rate)
