from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.schemas import Input, Name, Output, Phone, ShortText, not_sent
from app.models.enums import AccountStatus, Locale


class OrganizationCreate(Input):
    name: Name
    full_name: Name
    phone: Phone | None = None
    locale: Locale


class OrganizationUpdate(Input):
    name: Name = Field(default_factory=not_sent)
    name_ar: Name | None = None
    phone: Phone | None = None
    address: ShortText | None = None
    default_locale: Locale = Field(default_factory=not_sent)
    ai_reading_enabled: bool = Field(default_factory=not_sent)


class OrganizationOut(Output):
    id: UUID
    name: str
    name_ar: str | None
    phone: str | None
    address: str | None
    default_locale: Locale
    status: AccountStatus
    ai_reading_enabled: bool
    ai_monthly_reading_limit: int
    ai_readings_this_month: int
    created_at: datetime
    updated_at: datetime
