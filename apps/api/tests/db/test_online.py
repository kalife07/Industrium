"""The check of the hosted project, tried on the local one."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.storage import Storage
from app.scripts.online_check import (
    Problem,
    api_role_is_limited,
    storage_is_private,
    tables_are_current,
)
from app.seed import fill_own_account
from tests.db.conftest import Api, Database


@pytest.fixture
def connected(loop: asyncio.Runner) -> Callable[..., str]:
    async def go(url: str, check: Callable[[AsyncEngine], Awaitable[str]]) -> str:
        engine = create_async_engine(url, poolclass=NullPool)
        try:
            return await check(engine)
        finally:
            await engine.dispose()

    return lambda url, check: loop.run(go(url, check))


def test_tables_and_role(connected: Callable[..., str], database: Database) -> None:
    assert connected(database.owner_url, tables_are_current)
    assert connected(database.api_url, api_role_is_limited)
    with pytest.raises(Problem, match="see too much"):
        connected(database.owner_url, api_role_is_limited)


def test_storage(loop: asyncio.Runner) -> None:
    async def go(*, create: bool) -> str:
        settings = get_settings()
        url = str(settings.supabase_url).rstrip("/")
        key = settings.supabase_secret_key.get_secret_value()
        storage = Storage(url, key, f"test-{uuid4()}")
        async with httpx2.AsyncClient() as visitor:
            if create:
                await storage.ensure_bucket()
            try:
                return await storage_is_private(storage, visitor, url)
            finally:
                await storage.close()
                if create:
                    bucket = f"{url}/storage/v1/bucket/{storage.bucket}"
                    assert (await visitor.delete(bucket, headers={"apikey": key})).is_success

    assert loop.run(go(create=True))
    with pytest.raises(Problem, match="missing"):
        loop.run(go(create=False))


def test_demo_data_for_an_empty_account(
    loop: asyncio.Runner,
    database: Database,
    api: Api,
    login: Callable[[], UUID],
    as_owner: Callable[..., Any],
) -> None:
    user = login()
    email = f"{user}@example.test"
    with pytest.raises(SystemExit, match="No confirmed account"):
        loop.run(fill_own_account(database.owner_url, email))

    as_owner("UPDATE auth.users SET email_confirmed_at = now() WHERE id = $1", user)
    loop.run(fill_own_account(database.owner_url, email))
    me = api.as_user(user)
    assert me.get("/me").json()["email"] == email
    assert me.get("/payments").json()["meta"]["total"] > 0

    with pytest.raises(SystemExit, match="already has an agency"):
        loop.run(fill_own_account(database.owner_url, email))
