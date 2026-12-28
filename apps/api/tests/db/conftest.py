"""Everything here runs in a throwaway database, never in the development one."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import PostgresDsn
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.auth import get_signing_keys
from app.core.clock import today
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.storage import get_storage
from app.models import Base
from app.pdf.markup import Html
from app.pdf.printer import Printer, get_printer
from app.scripts.rows import add_in_order
from app.scripts.throwaway import plain, run, throwaway_database, with_name
from tests.db.connection import Connection
from tests.db.fake_storage import FakeStorage
from tests.db.world import World
from tests.images import PDF
from tests.tokens import FakeSigningKeys, claims, sign

NAME = "industrium_test"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.path.is_relative_to(__file__.removesuffix("conftest.py")):
            item.add_marker(pytest.mark.db)


@pytest.fixture(scope="session")
def loop() -> Iterator[asyncio.Runner]:
    with asyncio.Runner() as runner:
        yield runner


@dataclass(frozen=True)
class Database:
    owner_url: str
    api_url: str


@pytest.fixture(scope="session")
def database(loop: asyncio.Runner) -> Iterator[Database]:
    context = throwaway_database(NAME)
    owner_url = loop.run(context.__aenter__())
    try:
        run("alembic", "upgrade", "head", owner_url=owner_url)
        run("app.scripts.api_role", owner_url=owner_url)
        api_url = with_name(PostgresDsn(str(get_settings().database_url)), NAME)
        yield Database(owner_url, api_url)
    finally:
        loop.run(context.__aexit__(None, None, None))


Test = Callable[[Connection], Awaitable[None]]
Rule = Callable[[World], Awaitable[None]]
AsWorld = Callable[[Rule], None]


@pytest.fixture
def as_api(loop: asyncio.Runner, database: Database) -> Callable[[Test], None]:
    """Runs a test in a transaction that is always undone."""

    async def go(test: Test) -> None:
        raw = await asyncpg.connect(plain(database.api_url))
        try:
            transaction = raw.transaction()
            await transaction.start()
            try:
                await test(Connection(raw))
            finally:
                await transaction.rollback()
        finally:
            await raw.close()

    return lambda test: loop.run(go(test))


@asynccontextmanager
async def owner_connection(database: Database) -> AsyncIterator[Any]:
    raw = await asyncpg.connect(plain(database.owner_url))
    try:
        yield raw
    finally:
        await raw.close()


@pytest.fixture
def as_owner(loop: asyncio.Runner, database: Database) -> Callable[..., Any]:
    """Runs one statement as the database owner, and keeps it."""

    async def go(sql: str, *values: object) -> Any:
        async with owner_connection(database) as raw:
            return await raw.fetchval(sql, *values)

    return lambda sql, *values: loop.run(go(sql, *values))


@pytest.fixture
def login(as_owner: Callable[..., Any]) -> Callable[[], UUID]:
    """A new Supabase login without an account in the app."""

    def make() -> UUID:
        user = uuid4()
        as_owner("INSERT INTO auth.users (id, email) VALUES ($1, $2)", user, f"{user}@example.test")
        return user

    return make


@pytest.fixture
def world(as_api: Callable[[Test], None], login: Callable[[], UUID]) -> AsWorld:
    def go(rule: Rule) -> None:
        async def test(db: Connection) -> None:
            built = World(db, landlord_a, landlord_b, renter)
            await built.build()
            await rule(built)

        landlord_a, landlord_b, renter = login(), login(), login()
        as_api(test)

    return go


@pytest.fixture
def save(loop: asyncio.Runner, database: Database) -> Callable[..., None]:
    """Stores model rows for the tests that go through the API."""

    async def go(rows: tuple[Base, ...]) -> None:
        engine = create_async_engine(database.owner_url, poolclass=NullPool)
        async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
            await add_in_order(session, rows)
        await engine.dispose()

    return lambda *rows: loop.run(go(rows))


# ---- the API over HTTP ----


class Api:
    def __init__(self, client: TestClient) -> None:
        self.client = client

    def as_user(self, user: UUID) -> Person:
        token = sign(claims(user, get_settings().auth_issuer))
        return Person(self.client, user, {"Authorization": f"Bearer {token}"})


@dataclass(frozen=True)
class Person:
    client: TestClient
    user: UUID
    headers: dict[str, str]

    def get(self, path: str, **params: str) -> Any:
        return self.client.get(f"/api/v1{path}", headers=self.headers, params=params)

    def post(self, path: str, body: object, **headers: str) -> Any:
        return self.client.post(f"/api/v1{path}", headers=self.headers | headers, json=body)

    def patch(self, path: str, body: object) -> Any:
        return self.client.patch(f"/api/v1{path}", headers=self.headers, json=body)

    def delete(self, path: str) -> Any:
        return self.client.delete(f"/api/v1{path}", headers=self.headers)


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


class FakePrinter(Printer):
    """Keeps the pages. The browser tests make a real PDF."""

    def __init__(self) -> None:
        self.pages: list[Html] = []

    async def pdf(self, page: Html) -> bytes:
        self.pages.append(page)
        return PDF


@pytest.fixture
def printer() -> FakePrinter:
    return FakePrinter()


@pytest.fixture
def api(
    app: FastAPI,
    client: TestClient,
    database: Database,
    storage: FakeStorage,
    printer: FakePrinter,
) -> Api:
    # One connection per use: each test client has its own event loop.
    engine = create_async_engine(database.api_url, poolclass=NullPool)
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_signing_keys] = FakeSigningKeys
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_printer] = lambda: printer
    app.dependency_overrides[today] = lambda: date(2026, 6, 15)
    return Api(client)


@pytest.fixture
def landlord(api: Api, login: Callable[[], UUID]) -> Callable[..., Person]:
    def make(name: str = "Cedar Rentals") -> Person:
        person = api.as_user(login())
        body = {"name": name, "fullName": "Rana Example", "locale": "ar"}
        assert person.post("/organizations", body).status_code == 201
        return person

    return make
