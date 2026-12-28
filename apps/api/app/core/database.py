from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.config import get_settings
from app.models.enums import Role


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(
        str(get_settings().database_url),
        pool_pre_ping=True,
        # Supabase's session pooler allows 15 connections on the smallest plan, and Vercel may run
        # several copies of the API at the same time.
        pool_size=2,
        max_overflow=3,
        connect_args={"timeout": 5},
    )


Engine = Annotated[AsyncEngine, Depends(get_engine)]


async def get_session(engine: Engine) -> AsyncIterator[AsyncSession]:
    """One transaction per request: saved if the endpoint succeeds, undone if it raises."""
    async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
        yield session


# "function" scope commits before the response is sent, so a failed commit is never reported
# to the client as a success.
Session = Annotated[AsyncSession, Depends(get_session, scope="function")]


async def set_context(
    session: AsyncSession,
    *,
    user_id: UUID | None = None,
    organization_id: UUID | None = None,
    role: Role | None = None,
) -> None:
    """Tells row-level security who is asking, for this transaction only."""
    await session.execute(
        text(
            "SELECT set_config('app.user_id', :user_id, true),"
            " set_config('app.organization_id', :organization_id, true),"
            " set_config('app.role', :role, true)"
        ),
        {
            "user_id": str(user_id or ""),
            "organization_id": str(organization_id or ""),
            "role": role or "",
        },
    )
