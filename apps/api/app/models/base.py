from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    ARRAY,
    Date,
    DateTime,
    Dialect,
    ForeignKey,
    ForeignKeyConstraint,
    MetaData,
    Numeric,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeEngine

Money = Numeric(18, 2)
Rate = Numeric(18, 4)


class EnumText(TypeDecorator[StrEnum]):
    """A StrEnum stored as plain text."""

    impl = Text
    cache_ok = True

    def __init__(self, enum: type[StrEnum]) -> None:
        super().__init__()
        self.enum = enum

    def process_bind_param(self, value: StrEnum | None, dialect: Dialect) -> str | None:
        return None if value is None else self.enum(value).value

    def process_result_value(self, value: str | None, dialect: Dialect) -> StrEnum | None:
        return None if value is None else self.enum(value)


class Base(DeclarativeBase):
    """The migrations own the schema. Check constraints and policies exist only there."""

    metadata = MetaData(
        schema="app",
        naming_convention={
            "pk": "%(table_name)s_pkey",
            "uq": "%(table_name)s_%(column_0_N_name)s_key",
            "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
        },
    )
    type_annotation_map = {  # noqa: RUF012
        str: Text,
        date: Date,
        datetime: DateTime(timezone=True),
        Decimal: Money,
        UUID: Uuid,
        dict[str, Any]: JSONB,
        list[str]: ARRAY(Text),
    }


class Record(Base):
    """Columns every table has. IDs are made here so a row can be linked before it is saved."""

    __abstract__ = True

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=func.gen_random_uuid()
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OrganizationRecord(Record):
    __abstract__ = True

    organization_id: Mapped[UUID] = mapped_column(ForeignKey("app.organizations.id"))


def enum(kind: type[StrEnum]) -> TypeEngine[Any]:
    return EnumText(kind)


def same_organization(
    target: str, *columns: str, to: tuple[str, ...] = ("id",), ondelete: str | None = None
) -> ForeignKeyConstraint:
    """A link that can only point to a record of the same organization."""
    return ForeignKeyConstraint(
        ["organization_id", *columns],
        [f"app.{target}.{column}" for column in ("organization_id", *to)],
        ondelete=ondelete,
    )


def unique(*columns: str) -> UniqueConstraint:
    return UniqueConstraint(*columns)
