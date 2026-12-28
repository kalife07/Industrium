from typing import Any
from uuid import UUID, uuid4

from fastapi import Request
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


async def record(
    session: AsyncSession,
    request: Request,
    *,
    organization_id: UUID,
    actor_user_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID,
    changes: dict[str, Any] | None = None,
) -> None:
    """Never pass ID numbers, tokens or file paths in `changes`.

    The API may add audit rows but not read them, so this must not ask for the row back.
    """
    await session.execute(
        insert(AuditLog)
        .values(
            id=uuid4(),
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=changes,
            request_id=request.state.request_id,
        )
        .inline()
    )
