from decimal import Decimal
from uuid import UUID

from sqlalchemy import Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import OrganizationRecord, enum, same_organization, unique
from app.models.enums import Currency


class UtilityAccount(OrganizationRecord):
    """What a place costs now. A database trigger adds one for every new property; the others
    have only a name and exist nowhere else. An amount without its currency isn't possible."""

    __tablename__ = "utility_accounts"
    __table_args__ = (
        unique("property_id"),
        same_organization("properties", "property_id", ondelete="CASCADE"),
        Index("utility_accounts_organization_idx", "organization_id"),
    )

    property_id: Mapped[UUID | None]
    name: Mapped[str | None]
    water_amount: Mapped[Decimal | None]
    water_currency: Mapped[Currency | None] = mapped_column(enum(Currency))
    electricity_amount: Mapped[Decimal | None]
    electricity_currency: Mapped[Currency | None] = mapped_column(enum(Currency))
    tax_amount: Mapped[Decimal | None]
    tax_currency: Mapped[Currency | None] = mapped_column(enum(Currency))
    maintenance_amount: Mapped[Decimal | None]
    maintenance_currency: Mapped[Currency | None] = mapped_column(enum(Currency))
