"""Once a day, in the night in Beirut: `pnpm jobs:daily`. Safe to run again.

Online it starts at 01:10 (vercel.json), because on the day summer time begins the hour after
midnight doesn't exist.

Ends leases whose renewal has started, updates which properties are rented, and deletes uploads
that were never finished.
"""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core import audit
from app.core.clock import today
from app.core.database import get_engine, set_context
from app.core.storage import Storage, get_storage
from app.models import Document, Organization
from app.models.enums import DocumentStatus, Role
from app.modules.leases.occupancy import end_renewed_leases, sync_property_status

KEEP_UPLOADS = timedelta(days=1)  # their links stop working after two hours

logger = logging.getLogger(__name__)


async def run(engine: AsyncEngine, storage: Storage, day: date) -> int:
    """Returns for how many organizations it failed. Each has its own transaction."""
    async with AsyncSession(engine) as session, session.begin():
        await set_context(session, role=Role.ADMIN)
        organizations = list(await session.scalars(select(Organization.id)))
    failed = 0
    for organization_id in organizations:
        try:
            await _run_for(engine, storage, organization_id, day)
        except Exception:
            failed += 1
            logger.exception("The daily job failed for organization %s", organization_id)
    logger.info("Daily job: %d organizations, %d failed", len(organizations), failed)
    return failed


async def _run_for(engine: AsyncEngine, storage: Storage, organization_id: UUID, day: date) -> None:
    async with AsyncSession(engine) as session, session.begin():
        await set_context(session, organization_id=organization_id, role=Role.LANDLORD)
        for lease_id in await end_renewed_leases(session, organization_id, day):
            await audit.record(
                session,
                None,
                organization_id=organization_id,
                actor_user_id=None,
                action="LEASE_ENDED",
                entity_type="lease",
                entity_id=lease_id,
                changes={"by_renewal": True},
            )
        await sync_property_status(session, organization_id, day)
        unfinished = await session.scalars(
            sa.delete(Document)
            .where(
                Document.organization_id == organization_id,
                Document.status != DocumentStatus.AVAILABLE,
                Document.created_at < datetime.now(UTC) - KEEP_UPLOADS,
            )
            .returning(Document.storage_path)
        )
        paths = list(unfinished)
    await storage.remove(paths)


async def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    engine, storage = get_engine(), get_storage()
    try:
        return await run(engine, storage, today())
    finally:
        await engine.dispose()
        await storage.close()


if __name__ == "__main__":
    raise SystemExit(1 if asyncio.run(main()) else 0)
