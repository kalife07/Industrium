"""Runs migrations as the database owner, never as the API's own role."""

import asyncio
from typing import Any

from alembic import context
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_migration_settings
from app.models import Base

# Kept out of `app`, which the first migration creates and removes,
# and out of `public`, which Supabase exposes through its Data API.
VERSION_SCHEMA = "migrations"


# In the database on purpose, but models can't describe them: an exclusion constraint,
# which is reflected as an index, and the link to Supabase's own auth.users table.
ONLY_IN_MIGRATIONS = {("index", "leases_no_overlap"), ("foreign_key_constraint", "users_id_fkey")}


def include_object(_: Any, name: str | None, kind: str, reflected: bool, __: Any) -> bool:
    return not (reflected and (kind, name) in ONLY_IN_MIGRATIONS)


def include_name(name: str | None, kind: str, _: Any) -> bool:
    return kind != "schema" or name == Base.metadata.schema


def run(connection: Connection) -> None:
    connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {VERSION_SCHEMA}"))
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        version_table_schema=VERSION_SCHEMA,
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        compare_server_default=False,
    )
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    engine = create_async_engine(
        str(get_migration_settings().migration_database_url), poolclass=NullPool
    )
    async with engine.connect() as connection:
        await connection.run_sync(run)
    await engine.dispose()


asyncio.run(main())
