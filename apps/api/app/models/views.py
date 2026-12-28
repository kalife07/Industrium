"""Views made by the migration. They are tables here, but Alembic must not try to create them."""

from sqlalchemy import Boolean, Column, Date, MetaData, Numeric, Table, Text, Uuid

from app.models.base import EnumText
from app.models.enums import Currency

_metadata = MetaData(schema="app")

rent_charge_balances = Table(
    "rent_charge_balances",
    _metadata,
    Column("rent_charge_id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("lease_id", Uuid, nullable=False),
    Column("due_date", Date, nullable=False),
    Column("currency", EnumText(Currency), nullable=False),
    Column("amount", Numeric(18, 2), nullable=False),
    Column("paid_amount", Numeric(18, 2), nullable=False),
    Column("outstanding_amount", Numeric(18, 2), nullable=False),
    Column("payment_status", Text, nullable=False),
    Column("is_overdue", Boolean, nullable=False),
)

payment_balances = Table(
    "payment_balances",
    _metadata,
    Column("payment_id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("tenant_id", Uuid, nullable=False),
    Column("lease_id", Uuid, nullable=False),
    Column("currency", EnumText(Currency), nullable=False),
    Column("amount", Numeric(18, 2), nullable=False),
    Column("allocated_amount", Numeric(18, 2), nullable=False),
    Column("credit_amount", Numeric(18, 2), nullable=False),
)
