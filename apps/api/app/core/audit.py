from collections.abc import Collection
from typing import Any
from uuid import UUID, uuid4

from fastapi import Request
from pydantic_core import to_jsonable_python
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.schemas import Input
from app.models import AuditLog, Base


def apply_changes(
    row: Base,
    data: Input,
    *,
    secret: Collection[str] = frozenset(),
    skip: Collection[str] = frozenset(),
) -> dict[str, Any]:
    """Sets the fields that were sent and are different. Returns before and after, for the log.

    Of a `secret` field, such as an ID number, the log only learns that it changed.
    What isn't a column of this row is in `skip`.
    """
    changes = {}
    for field, value in data.model_dump(exclude_unset=True, exclude=set(skip)).items():
        before = getattr(row, field)
        if before != value:
            setattr(row, field, value)
            shown = {"changed": True} if field in secret else {"from": before, "to": value}
            changes[field] = to_jsonable_python(shown)
    return changes


async def record(
    session: AsyncSession,
    request: Request | None,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID,
    changes: dict[str, Any] | None = None,
) -> None:
    """Never pass ID numbers, tokens or file paths in `changes`. The daily job has no request and
    no user.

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
            request_id=request and request.state.request_id,
        )
        .inline()
    )
