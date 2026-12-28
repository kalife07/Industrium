from uuid import UUID

from pydantic import Field

from app.core.schemas import Input, Name, Output, Phone, not_sent
from app.models.enums import AccountStatus, Locale, Role


class MyOrganization(Output):
    id: UUID
    name: str
    status: AccountStatus


class Me(Output):
    id: UUID
    role: Role
    full_name: str
    email: str
    phone: str | None
    locale: Locale
    organization: MyOrganization | None


class MeUpdate(Input):
    full_name: Name = Field(default_factory=not_sent)
    phone: Phone | None = None
    locale: Locale = Field(default_factory=not_sent)
