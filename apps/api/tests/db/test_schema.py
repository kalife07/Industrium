import re
from collections.abc import Callable
from typing import Any

import pytest

from app.models import Base
from app.models.base import EnumText


def test_enums_match_the_check_constraints(as_owner: Callable[..., Any]) -> None:
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if not isinstance(column.type, EnumText):
                continue
            check = as_owner(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint"
                " WHERE conrelid = $1::text::regclass AND conname = $2",
                f"app.{table.name}",
                f"{table.name}_{column.name}_check",
            )
            assert check, f"{table.name}.{column.name} has no check constraint"
            allowed = set(re.findall(r"'([^']+)'::text", check))
            assert allowed == {str(value) for value in column.type.enum}, column


def test_every_table_has_row_level_security(as_owner: Callable[..., Any]) -> None:
    unprotected = as_owner(
        "SELECT array_agg(relname::text) FROM pg_class"
        " WHERE relnamespace = 'app'::regnamespace AND relkind = 'r' AND NOT relrowsecurity"
    )
    assert unprotected is None


def test_the_api_role_cannot_bypass_it(as_owner: Callable[..., Any]) -> None:
    assert as_owner(
        "SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb)"
        " FROM pg_roles WHERE rolname = 'app_api'"
    )


@pytest.mark.parametrize("role", ["anon", "authenticated", "service_role"])
def test_supabase_data_api_roles_have_no_access(as_owner: Callable[..., Any], role: str) -> None:
    assert not as_owner("SELECT has_schema_privilege($1, 'app', 'USAGE')", role)


@pytest.mark.parametrize(
    "table",
    ["payments", "payment_allocations", "rent_charges", "expenses", "leases", "audit_logs"],
)
def test_financial_records_cannot_be_deleted(as_owner: Callable[..., Any], table: str) -> None:
    assert not as_owner("SELECT has_table_privilege('app_api', $1, 'DELETE')", f"app.{table}")


@pytest.mark.parametrize(
    "column",
    [
        ("users", "role"),
        ("users", "status"),
        ("users", "organization_id"),
        ("organizations", "status"),
        ("organizations", "ai_monthly_reading_limit"),
        ("payments", "amount"),
        ("payments", "exchange_rate"),
        ("rent_charges", "amount"),
        ("exchange_rates", "rate"),
        ("payment_allocations", "amount_in_charge_currency"),
    ],
    ids=".".join,
)
def test_columns_the_api_cannot_change(as_owner: Callable[..., Any], column: Any) -> None:
    table, name = column
    assert not as_owner(
        "SELECT has_column_privilege('app_api', $1, $2, 'UPDATE')", f"app.{table}", name
    )


def test_the_api_cannot_read_the_audit_log(as_owner: Callable[..., Any]) -> None:
    assert not as_owner("SELECT has_table_privilege('app_api', 'app.audit_logs', 'SELECT')")
