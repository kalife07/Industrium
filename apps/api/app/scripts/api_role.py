"""Gives the app_api database role the password found in DATABASE_URL. Run after migrating."""

import asyncio
import hashlib
import hmac
import os
from base64 import b64encode

from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_migration_settings, get_settings

ROLE = "app_api"


def scram(password: str) -> str:
    """What Postgres itself would store (RFC 5803). Supabase logs the commands that change a role,
    so the password must not be in them."""
    if not password.isascii():
        raise SystemExit("The password in DATABASE_URL may only have ASCII characters.")
    salt, rounds = os.urandom(16), 4096
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    client = hmac.digest(salted, b"Client Key", "sha256")
    keys = hashlib.sha256(client).digest(), hmac.digest(salted, b"Server Key", "sha256")
    stored, server = (b64encode(key).decode() for key in keys)
    return f"SCRAM-SHA-256${rounds}:{b64encode(salt).decode()}${stored}:{server}"


async def set_password() -> None:
    url = make_url(str(get_settings().database_url))
    # Behind Supabase's pooler the user is written app_api.<project>.
    if (url.username or "").split(".")[0] != ROLE or not url.password:
        raise SystemExit(f"DATABASE_URL must use the {ROLE} role, with a password.")

    engine = create_async_engine(
        str(get_migration_settings().migration_database_url), poolclass=NullPool
    )
    async with engine.begin() as connection:
        # ALTER ROLE takes no parameters, so Postgres itself quotes the password.
        statement = await connection.scalar(
            text("SELECT format('ALTER ROLE app_api PASSWORD %L', CAST(:password AS text))"),
            {"password": scram(str(url.password))},
        )
        await connection.exec_driver_sql(str(statement))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(set_password())
