"""What follows from the leases by itself: at each lease change, and once a day."""

from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Lease, Property
from app.models.enums import LeaseStatus, PropertyStatus


async def sync_property_status(
    session: AsyncSession, organization_id: UUID, today: date, property_id: UUID | None = None
) -> None:
    """Rented while an active lease has started, even past its agreed end. A free property that
    is being renovated stays so. Without `property_id`, all properties."""
    leased = (
        select(Lease.id)
        .where(
            Lease.property_id == Property.id,
            Lease.status == LeaseStatus.ACTIVE,
            Lease.start_date <= today,
        )
        .correlate(Property)
        .exists()
    )
    is_rented = Property.status == PropertyStatus.RENTED
    for condition, status in (
        (sa.and_(leased, ~is_rented), PropertyStatus.RENTED),
        (sa.and_(~leased, is_rented), PropertyStatus.VACANT),
    ):
        update = sa.update(Property).where(Property.organization_id == organization_id, condition)
        if property_id:
            update = update.where(Property.id == property_id)
        await session.execute(
            update.values(status=status), execution_options={"synchronize_session": False}
        )


async def end_renewed_leases(
    session: AsyncSession, organization_id: UUID, today: date, renewal_id: UUID | None = None
) -> list[UUID]:
    """Ends each lease whose renewal has started. Without `renewal_id`, for all renewals."""
    renewal = aliased(Lease)
    query = (
        select(Lease.id)
        .join(renewal, renewal.previous_lease_id == Lease.id)
        .where(
            Lease.organization_id == organization_id,
            Lease.status == LeaseStatus.ACTIVE,
            renewal.status == LeaseStatus.ACTIVE,
            renewal.start_date <= today,
        )
        .with_for_update(of=renewal)  # so it can't be cancelled at the same moment
    )
    if renewal_id:
        query = query.where(renewal.id == renewal_id)
    started = list(await session.scalars(query))
    ended = await session.scalars(
        sa.update(Lease)
        .where(Lease.id.in_(started), Lease.status == LeaseStatus.ACTIVE)
        .values(status=LeaseStatus.ENDED, ended_by_renewal=True)
        .returning(Lease.id),
        execution_options={"synchronize_session": False},
    )
    return list(ended)
