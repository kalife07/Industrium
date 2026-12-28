"""Gives the app_api database role the password found in DATABASE_URL. Run after migrating."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_migration_settings, get_settings

ROLE = "app_api"


async def set_password() -> None:
    url = get_settings().database_url.hosts()[0]
    # Behind Supabase's pooler the user is written app_api.<project>.
    if (url["username"] or "").split(".")[0] != ROLE or not url["password"]:
        raise SystemExit(f"DATABASE_URL must use the {ROLE} role, with a password.")

    engine = create_async_engine(
        str(get_migration_settings().migration_database_url), poolclass=NullPool
    )
    async with engine.begin() as connection:
        # ALTER ROLE takes no parameters, so Postgres itself quotes the password.
        statement = await connection.scalar(
            text("SELECT format('ALTER ROLE app_api PASSWORD %L', CAST(:password AS text))"),
            {"password": url["password"]},
        )
        await connection.exec_driver_sql(str(statement))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(set_password())
