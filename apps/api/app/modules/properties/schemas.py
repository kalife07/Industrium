from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from app.core.pagination import Page, PageRequest
from app.core.schemas import Input, Money, Name, Output, Phone, not_sent
from app.models.enums import Caza, PropertyStatus, PropertyType

Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Area = Annotated[Money, Field(gt=0, max_digits=8, decimal_places=2)]
Spaces = Annotated[int, Field(ge=0, le=999)]
# RENTED is never typed in: it comes from the lease.
ChosenStatus = Literal[PropertyStatus.VACANT, PropertyStatus.UNDER_RENOVATION]


class OptionalDetails(Input):
    reference: Name | None = None
    neighborhood: Name | None = None
    building: Name | None = None
    floor: Name | None = None
    area_m2: Area | None = Field(default=None, alias="areaM2")
    owner_name: Name | None = None
    owner_name_ar: Name | None = None
    owner_phone: Phone | None = None
    cadastral_zone: Name | None = None
    parcel_number: Name | None = None
    section_number: Name | None = None
    notes: Notes | None = None


class PropertyCreate(OptionalDetails):
    type: PropertyType
    status: ChosenStatus = PropertyStatus.VACANT
    caza: Caza
    city: Name
    parking_spaces: Spaces = 0
    has_storage: bool = False


class PropertyUpdate(OptionalDetails):
    type: PropertyType = Field(default_factory=not_sent)
    status: ChosenStatus = Field(default_factory=not_sent)
    caza: Caza = Field(default_factory=not_sent)
    city: Name = Field(default_factory=not_sent)
    parking_spaces: Spaces = Field(default_factory=not_sent)
    has_storage: bool = Field(default_factory=not_sent)


class PropertyFilters(PageRequest):
    status: PropertyStatus | None = None
    type: PropertyType | None = None
    caza: Caza | None = None
    building: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=200)
    q: str | None = Field(default=None, max_length=200)


class CurrentLease(Output):
    id: UUID
    tenant_id: UUID
    tenant_name: str
    end_date: date


class PropertyOut(Output):
    id: UUID
    type: PropertyType
    status: PropertyStatus
    reference: str | None
    caza: Caza
    city: str
    neighborhood: str | None
    building: str | None
    floor: str | None
    area_m2: Money | None = Field(alias="areaM2")
    parking_spaces: int
    has_storage: bool
    owner_name: str | None
    owner_name_ar: str | None
    owner_phone: str | None
    cadastral_zone: str | None
    parcel_number: str | None
    section_number: str | None
    notes: str | None
    current_lease: CurrentLease | None = None
    created_at: datetime
    updated_at: datetime


class PropertyList(Page[PropertyOut]):
    pass


class BuildingSummary(Output):
    """Units with the same building name, city and caza."""

    name: str
    caza: Caza
    city: str
    units: int
    rented: int
    vacant: int
    under_renovation: int


class PropertyGroup(Output):
    """A building with several units, or one property by itself. The other field is null."""

    building: BuildingSummary | None = None
    property: PropertyOut | None = None


class PropertyGroupList(Page[PropertyGroup]):
    pass
