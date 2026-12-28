import asyncio
from collections import Counter
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import asyncpg

from app.scripts.throwaway import plain
from tests.db.conftest import Database
from tests.db.connection import Connection
from tests.db.world import ALLOCATION, PAYMENT, World

PAYMENTS = 30


def test_simultaneous_payments(
    loop: asyncio.Runner,
    database: Database,
    login: Callable[[], UUID],
    as_owner: Callable[..., Any],
) -> None:
    """Thirty people pay $100 of the same $500 at once: five fit, and no receipt number is lost."""
    landlords = login(), login(), login()

    async def connect() -> Any:
        return await asyncpg.connect(plain(database.api_url))

    async def pay(world: World) -> str:
        raw = await connect()
        try:
            async with raw.transaction():
                db = Connection(raw)
                await db.become(world.landlord_a, world.a, "LANDLORD")
                receipt = await db.value(
                    "UPDATE app.organizations SET next_receipt_number = next_receipt_number + 1"
                    " WHERE id = $1 RETURNING next_receipt_number - 1",
                    world.a,
                )
                payment = uuid4()
                await db.run(PAYMENT, *world.payment(payment, receipt, 100, "USD", None))
                hundred = Decimal(100)
                await db.run(ALLOCATION, world.a, payment, world.charges[0], hundred, hundred, None)
            return "paid"
        except asyncpg.RaiseError as error:
            return str(error)
        finally:
            await raw.close()

    async def go() -> tuple[World, Counter[str]]:
        raw = await connect()
        try:
            world = World(Connection(raw), *landlords)
            async with raw.transaction():
                await world.build()
        finally:
            await raw.close()
        return world, Counter(await asyncio.gather(*(pay(world) for _ in range(PAYMENTS))))

    world, results = loop.run(go())
    assert results == {"paid": 5, "ALLOCATION_EXCEEDS_CHARGE": PAYMENTS - 5}
    numbers = as_owner(
        "SELECT array_agg(receipt_number ORDER BY receipt_number) FROM app.payments"
        " WHERE organization_id = $1 AND received_on = $2",
        *(world.a, date(2026, 1, 5)),
    )
    assert numbers == [1, 2, 3, 4, 5]
