from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.core.auth import Landlord
from app.core.clock import Today
from app.core.database import Session
from app.core.pagination import PageRequest
from app.modules.exchange_rates import service
from app.modules.exchange_rates.schemas import (
    CurrentRateFilters,
    ExchangeRateCreate,
    ExchangeRateList,
    ExchangeRateOut,
)

router = APIRouter(prefix="/exchange-rates", tags=["exchange rates"])


@router.get("")
async def list_exchange_rates(
    page: Annotated[PageRequest, Query()], landlord: Landlord, session: Session
) -> ExchangeRateList:
    """Latest first."""
    return await service.find(session, landlord.organization.id, page)


@router.post("", status_code=HTTPStatus.CREATED)
async def set_exchange_rate(
    data: ExchangeRateCreate, landlord: Landlord, session: Session, request: Request, today: Today
) -> ExchangeRateOut:
    """A correction is a new rate. Payments that were already recorded keep theirs."""
    return await service.create(session, request, landlord, data, today)


@router.get("/current")
async def get_current_exchange_rate(
    filters: Annotated[CurrentRateFilters, Query()],
    landlord: Landlord,
    session: Session,
    today: Today,
) -> ExchangeRateOut:
    return await service.current(session, landlord.organization.id, filters.on or today)
