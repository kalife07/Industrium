from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.pagination import Page, PageRequest
from app.core.schemas import Input, Money, MoneyInput, Name, Output, not_sent
from app.models.enums import Caza, Currency, PropertyType


class BillInput(Input):
    amount: MoneyInput
    currency: Currency


class UtilityCreate(Input):
    """A place that isn't one of the properties."""

    name: Name


class UtilityUpdate(Input):
    """A bill that is left out stays as it is. `null` means that there is none."""

    name: Name = Field(default_factory=not_sent)
    water: BillInput | None = None
    electricity: BillInput | None = None
    tax: BillInput | None = None
    maintenance: BillInput | None = None


class UtilityFilters(PageRequest):
    q: str | None = Field(default=None, max_length=200)


class Bill(Output):
    amount: Money
    currency: Currency


class UtilityProperty(Output):
    id: UUID
    type: PropertyType
    reference: str | None
    building: str | None
    floor: str | None
    neighborhood: str | None
    city: str
    caza: Caza


class UtilityOut(Output):
    """Either `property` or `name` is filled in. The other is null."""

    id: UUID
    name: str | None
    property: UtilityProperty | None
    water: Bill | None
    electricity: Bill | None
    tax: Bill | None
    maintenance: Bill | None
    created_at: datetime
    updated_at: datetime


class UtilityList(Page[UtilityOut]):
    pass
