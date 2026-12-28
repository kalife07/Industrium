from typing import Any
from uuid import UUID

import asyncpg
import pytest


class Connection:
    """The API's own database role, seen from one person at a time."""

    def __init__(self, raw: Any) -> None:
        self.raw = raw

    async def become(
        self, user: UUID | None, organization: UUID | None = None, role: str = ""
    ) -> None:
        await self.raw.execute(
            "SELECT set_config('app.user_id', $1, true),"
            " set_config('app.organization_id', $2, true), set_config('app.role', $3, true)",
            str(user or ""),
            str(organization or ""),
            role,
        )

    async def run(self, sql: str, *values: object) -> int:
        """Returns how many rows were touched."""
        async with self.raw.transaction():
            status: str = await self.raw.execute(sql, *values)
        return int(status.split()[-1]) if status[-1].isdigit() else 0

    async def value(self, sql: str, *values: object) -> Any:
        async with self.raw.transaction():
            return await self.raw.fetchval(sql, *values)

    async def refused(self, reason: str, sql: str, *values: object) -> None:
        """The statement must fail, and for this reason."""
        with pytest.raises(asyncpg.PostgresError) as error:
            await self.run(sql, *values)
        details = f"{error.value} {getattr(error.value, 'constraint_name', '')}"
        assert reason in details, details
