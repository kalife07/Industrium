"""Lists come as {data, meta}. See docs/api.md, section 2."""

from collections.abc import Sequence
from typing import Any

from pydantic import Field
from sqlalchemy import Row, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.schemas import Input, Output


class PageRequest(Input):
    page: int = Field(default=1, ge=1, le=100_000)
    page_size: int = Field(default=20, ge=1, le=100)


class PageMeta(Output):
    page: int
    page_size: int
    total: int


class Page[T](Output):
    data: list[T]
    meta: PageMeta


async def fetch_page[*Ts](
    session: AsyncSession, query: Select[*Ts], request: PageRequest
) -> tuple[Sequence[Row[*Ts]], PageMeta]:
    """`query` must have an order that never ties, or a row could show up on two pages."""
    total = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows: Any = await session.execute(
        query.limit(request.page_size).offset((request.page - 1) * request.page_size)
    )
    return rows.all(), PageMeta(page=request.page, page_size=request.page_size, total=total or 0)
