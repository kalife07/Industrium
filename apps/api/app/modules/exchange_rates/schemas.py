from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from app.core.pagination import Page
from app.core.schemas import Input, Output, Rate, RateInput

# No lease in this app is older. It catches a year typed wrong, such as 0226.
RecordedDay = Annotated[date, Field(ge=date(1992, 7, 24), le=date(2100, 12, 31))]


class ExchangeRateCreate(Input):
    rate: RateInput = Field(description="LBP per 1 USD")
    effective_date: RecordedDay | None = Field(default=None, description="Today, unless given")
    confirm_rate: bool = Field(
        default=False, description="Accepts a rate more than 20% away from the current one"
    )


class ExchangeRateOut(Output):
    id: UUID
    rate: Rate
    effective_date: date
    set_by_user_id: UUID
    created_at: datetime


class ExchangeRateList(Page[ExchangeRateOut]):
    pass


class CurrentRateFilters(Input):
    on: RecordedDay | None = None
