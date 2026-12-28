"""Tries the hosted Supabase project for real, because it can differ from the local one."""

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta
from uuid import uuid4

import httpx2
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.auth import ALGORITHMS
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.storage import MAX_BYTES, Storage, get_storage
from app.scripts.throwaway import API_FOLDER

PDF = b"%PDF-1.4\n%%EOF\n"


class Problem(Exception):
    """In words, without any value."""


Check = Callable[[], Awaitable[str]]


async def tables_are_current(owner: AsyncEngine) -> str:
    newest = ScriptDirectory.from_config(Config(API_FOLDER / "alembic.ini")).get_current_head()
    async with owner.connect() as connection:
        version = await connection.scalar(
            text("SELECT version_num FROM migrations.alembic_version")
        )
    if version != newest:
        raise Problem("The tables are not up to date. Run: pnpm online migrate")
    return f"version {version}"


async def api_role_is_limited(api: AsyncEngine) -> str:
    async with api.connect() as connection:
        role = await connection.scalar(text("SELECT current_user"))
        too_strong = await connection.scalar(
            text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        )
        # Without saying who is asking, row-level security must hide everything.
        seen = await connection.scalar(text("SELECT count(*) FROM app.organizations"))
    if role != "app_api" or too_strong:
        raise Problem("The API connects with a role that can see too much.")
    if seen:
        raise Problem("Row-level security doesn't hide the agencies.")
    return "app_api signs in and row-level security hides everything from it"


async def storage_is_private(storage: Storage, http: httpx2.AsyncClient, url: str) -> str:
    rules = (await storage.bucket_rules()) or {}
    if rules.get("public") is not False or rules.get("file_size_limit") != MAX_BYTES:
        raise Problem("The file storage is missing or not private. Run: pnpm online migrate")
    path = f"online-check/{uuid4()}.pdf"
    await storage.save(path, PDF, "application/pdf")
    try:
        link = (await storage.links([path], timedelta(minutes=1)))[path]
        if (await http.get(link)).content != PDF:
            raise Problem("A stored file can't be opened through its link.")
        for kind in ("", "public/"):
            address = f"{url}/storage/v1/object/{kind}{storage.bucket}/{path}"
            if (await http.get(address)).is_success:
                raise Problem("A stored file can be opened without a link.")
    finally:
        await storage.remove([path])
    return "a test file opens with its link only, and was deleted"


async def sign_in_is_safe(http: httpx2.AsyncClient, url: str, key: str) -> str:
    keys = (await http.get(f"{url}/auth/v1/.well-known/jwks.json")).json().get("keys", [])
    if not {one.get("alg") for one in keys} & set(ALGORITHMS):
        raise Problem("Supabase still signs in with an old shared secret. See docs/launch.md.")
    answer = await http.get(f"{url}/auth/v1/settings", headers={"apikey": key})
    if not answer.is_success:
        raise Problem("Supabase refuses the publishable key.")
    settings = answer.json()
    if settings["mailer_autoconfirm"] or not settings["external"]["email"]:
        raise Problem("Emails don't have to be confirmed. Run: pnpm online sign-in")
    signing_up = "closed" if settings["disable_signup"] else "open to anyone with the address"
    return f"emails must be confirmed; new accounts are {signing_up}"


async def data_api_is_closed(http: httpx2.AsyncClient, url: str, key: str) -> str:
    answer = await http.get(
        f"{url}/rest/v1/organizations", headers={"apikey": key, "Accept-Profile": "app"}
    )
    if answer.is_success:
        raise Problem("Supabase's Data API shows our tables. Remove `app` from its schemas.")
    return "our tables can't be reached through it"


async def visitors_are_told_apart(owner: AsyncEngine) -> str:
    async with owner.connect() as connection:
        address = await connection.scalar(
            text("SELECT host(ip) FROM auth.sessions ORDER BY created_at DESC LIMIT 1")
        )
    if address is None:
        return "nobody has signed in yet, so not checked"
    return f"the last sign-in came from {address}. It must be your own address, not the server's"


async def try_all(checks: dict[str, Check]) -> AsyncIterator[tuple[bool, str, str]]:
    for name, check in checks.items():
        try:
            yield True, name, await check()
        except Problem as problem:
            yield False, name, str(problem)
        except ApiError as error:
            yield False, name, error.body.code
        except Exception as error:
            # Only the kind: the text could contain an address with a password.
            yield False, name, type(error).__name__


async def main(owner_url: str, key: str) -> int:
    settings = get_settings()
    url = str(settings.supabase_url).rstrip("/")
    owner = create_async_engine(owner_url, poolclass=NullPool)
    api = create_async_engine(str(settings.database_url), poolclass=NullPool)
    storage = get_storage()
    failed = 0
    async with httpx2.AsyncClient(timeout=30) as http:
        checks: dict[str, Check] = {
            "Tables": lambda: tables_are_current(owner),
            "API's database role": lambda: api_role_is_limited(api),
            "File storage": lambda: storage_is_private(storage, http, url),
            "Sign-in": lambda: sign_in_is_safe(http, url, key),
            "Data API": lambda: data_api_is_closed(http, url, key),
            "Visitor addresses": lambda: visitors_are_told_apart(owner),
        }
        async for ok, name, detail in try_all(checks):
            failed += not ok
            print(f"{'ok  ' if ok else 'FAIL'}  {name}: {detail}", flush=True)
    await owner.dispose()
    await api.dispose()
    await storage.close()
    return 1 if failed else 0
