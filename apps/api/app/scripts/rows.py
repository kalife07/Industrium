from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Base


async def add_in_order(session: AsyncSession, rows: Iterable[Base]) -> None:
    """Saves parents before children. The models link by ID only, so SQLAlchemy can't tell."""
    rows = list(rows)
    for table in Base.metadata.sorted_tables:
        session.add_all(row for row in rows if row.__table__ is table)
        await session.flush()
