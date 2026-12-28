from datetime import date
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.auth import Landlord
from app.core.clock import Today
from app.core.database import Session
from app.core.errors import ApiError
from app.models.enums import Currency
from app.modules.dashboard import service
from app.modules.dashboard.schemas import Alerts, IncomeByMonth, Summary
from app.modules.leases.schedule import ONE_DAY, add_months

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

MAX_MONTHS = 24
Month = Annotated[str | None, Query(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$", examples=["2026-01"])]


def _invalid(field: str, code: str) -> ApiError:
    return ApiError(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "VALIDATION_ERROR",
        "Some fields are invalid.",
        {"fields": [{"field": field, "code": code}]},
    )


@router.get("/summary")
async def get_dashboard_summary(
    landlord: Landlord,
    session: Session,
    today: Today,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> Summary:
    """The current month, unless `from` and `to` say otherwise."""
    start = start or (end or today).replace(day=1)
    end = end or add_months(start.replace(day=1), 1) - ONE_DAY
    if end < start:
        raise _invalid("to", "BEFORE_FROM")
    return await service.summary(session, landlord.organization.id, start, end, today)


@router.get("/income-by-month")
async def get_income_by_month(
    landlord: Landlord,
    session: Session,
    today: Today,
    currency: Currency,
    first: Annotated[Month, Query(alias="from")] = None,
    last: Annotated[Month, Query(alias="to")] = None,
) -> IncomeByMonth:
    """The last 12 months, unless `from` and `to` say otherwise."""
    end = date.fromisoformat(f"{last}-01") if last else today.replace(day=1)
    start = date.fromisoformat(f"{first}-01") if first else add_months(end, -11)
    if end < start:
        raise _invalid("to", "BEFORE_FROM")
    if add_months(start, MAX_MONTHS) <= end:
        raise _invalid("to", "MORE_THAN_24_MONTHS")
    return await service.income_by_month(session, landlord.organization.id, start, end, currency)


@router.get("/alerts")
async def get_dashboard_alerts(landlord: Landlord, session: Session, today: Today) -> Alerts:
    """Overdue rent, and leases ending within 90 days or already past their end."""
    return await service.alerts(session, landlord.organization.id, today)
