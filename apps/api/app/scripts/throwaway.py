"""A database that exists only while something is being checked. Never the development one."""

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
from pydantic import PostgresDsn

from app.core.config import get_migration_settings

API_FOLDER = Path(__file__).parents[2]
LOCAL_HOSTS = {"localhost", "127.0.0.1"}

# The things the migrations and the demo data expect Supabase to have made already.
SUPABASE_STUB = """
CREATE SCHEMA extensions;
CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY, email text, email_confirmed_at timestamptz);
"""


def refuse_unless_local(url: PostgresDsn) -> None:
    if {host["host"] for host in url.hosts()} - LOCAL_HOSTS:
        raise SystemExit("This only runs against a local database.")


def plain(url: PostgresDsn | str) -> str:
    """The form asyncpg accepts."""
    return str(url).replace("postgresql+asyncpg://", "postgresql://")


def with_name(url: PostgresDsn, name: str) -> str:
    return str(url).removesuffix(url.path or "").rstrip("/") + f"/{name}"


def run(*command: str, owner_url: str) -> None:
    """Runs a module of this project against the given database."""
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", *command],
        cwd=API_FOLDER,
        env={**os.environ, "MIGRATION_DATABASE_URL": owner_url},
        check=True,
    )


@asynccontextmanager
async def throwaway_database(name: str) -> AsyncIterator[str]:
    """Yields the owner's URL. `name` must start with industrium_, so nothing else is dropped."""
    if not name.startswith("industrium_"):
        raise ValueError(name)
    server = get_migration_settings().migration_database_url
    refuse_unless_local(server)
    url = with_name(server, name)

    admin = await asyncpg.connect(plain(server))
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {name} TEMPLATE template0")
        try:
            database = await asyncpg.connect(plain(url))
            try:
                await database.execute(SUPABASE_STUB)
            finally:
                await database.close()
            yield url
        finally:
            await admin.execute(f"DROP DATABASE {name} WITH (FORCE)")
    finally:
        await admin.close()
