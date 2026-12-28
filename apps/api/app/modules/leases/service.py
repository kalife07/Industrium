"""The life of a lease. See docs/database.md, section 7.

Locks are always taken in the same order, so two requests can't wait for each other: the lease,
the one it renews, the property, the tenant.
"""

from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import Request
from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import audit
from app.core.auth import LandlordAccount
from app.core.errors import ApiError, not_found
from app.core.pagination import PageRequest, fetch_page
from app.core.storage import Storage
from app.models import Document, Lease, Payment, PaymentAllocation, Property, RentCharge, Tenant
from app.models.enums import Currency, DocumentType, LeaseStatus
from app.models.views import rent_charge_balances
from app.modules.documents.schemas import DocumentOut
from app.modules.documents.service import save_generated
from app.modules.leases.occupancy import end_renewed_leases, sync_property_status
from app.modules.leases.schedule import (
    MONTHS_PER_PERIOD,
    ONE_DAY,
    Period,
    periods,
    protected_end_date,
)
from app.modules.leases.schemas import (
    ContractRequest,
    LeaseActivate,
    LeaseCancel,
    LeaseCreate,
    LeaseEnd,
    LeaseFilters,
    LeaseList,
    LeaseOut,
    LeaseRenew,
    LeaseTerminate,
    LeaseTerms,
    LeaseUpdate,
    LeaseWarning,
    PlannedCharge,
    PropertyRef,
    RentChargeList,
    RentChargeOut,
    ScheduleFilters,
    SchedulePreview,
    TenantRef,
)
from app.pdf.printer import Printer
from app.pdf.templates import lease_v1

OLD_RENT_LAST_DAY = date(1992, 7, 23)
ZERO = Decimal("0.00")
RENEWABLE = {LeaseStatus.ACTIVE, LeaseStatus.ENDED}
OPEN = {LeaseStatus.DRAFT, LeaseStatus.ACTIVE}


def _conflict(code: str, message: str, **details: object) -> ApiError:
    return ApiError(HTTPStatus.CONFLICT, code, message, details)


def _refused(code: str, message: str, **details: object) -> ApiError:
    return ApiError(HTTPStatus.UNPROCESSABLE_ENTITY, code, message, details)


def _invalid(field: str, code: str) -> ApiError:
    """The same shape as when a field fails its own check."""
    return _refused(
        "VALIDATION_ERROR", "Some fields are invalid.", fields=[{"field": field, "code": code}]
    )


# ---- reading ----


async def find(
    session: AsyncSession, organization_id: UUID, filters: LeaseFilters, today: date
) -> LeaseList:
    query = _with_links(organization_id)
    for column, value in (
        (Lease.status, filters.status),
        (Lease.property_id, filters.property_id),
        (Lease.tenant_id, filters.tenant_id),
    ):
        if value:
            query = query.where(column == value)
    if filters.ends_before:
        query = query.where(Lease.end_date < filters.ends_before)
    query = query.order_by(Lease.start_date.desc(), Lease.created_at.desc(), Lease.id)
    rows, meta = await fetch_page(session, query, filters)
    return LeaseList(data=[_output(*row, today) for row in rows], meta=meta)


async def get(
    session: AsyncSession, organization_id: UUID, lease_id: UUID, today: date
) -> LeaseOut:
    query = _with_links(organization_id).where(Lease.id == lease_id)
    # Again from the database, which sets updated_at and sometimes the status.
    row = (await session.execute(query, execution_options={"populate_existing": True})).first()
    if row is None:
        raise not_found()
    return _output(*row, today)


def _with_links(
    organization_id: UUID,
) -> Select[Lease, Property, Tenant, Lease | None, UUID | None, UUID | None]:
    previous, renewal = aliased(Lease), aliased(Lease)
    contract = (
        select(Document.id)
        .where(Document.lease_id == Lease.id, Document.type == DocumentType.LEASE_CONTRACT)
        .order_by(Document.created_at.desc(), Document.id)
        .limit(1)
        .correlate(Lease)
        .scalar_subquery()
    )
    return (
        select(
            Lease,
            Property,
            Tenant,
            previous,
            renewal.id.label("renewal_id"),
            sa.case((Lease.template_version.is_not(None), contract)).label("contract_id"),
        )
        .join(Property, Property.id == Lease.property_id)
        .join(Tenant, Tenant.id == Lease.tenant_id)
        .outerjoin(previous, previous.id == Lease.previous_lease_id)
        .outerjoin(
            renewal,
            sa.and_(renewal.previous_lease_id == Lease.id, renewal.status != LeaseStatus.CANCELLED),
        )
        .where(Lease.organization_id == organization_id)
    )


def _output(
    lease: Lease,
    unit: Property,
    tenant: Tenant,
    previous: Lease | None,
    renewal_id: UUID | None,
    contract_id: UUID | None,
    today: date,
) -> LeaseOut:
    return LeaseOut(
        **LeaseTerms.model_validate(lease).model_dump(),
        property=PropertyRef.model_validate(unit),
        tenant=TenantRef.model_validate(tenant),
        renewal_lease_id=renewal_id,
        yearly_rent=_yearly_rent(lease),
        contract_document_id=contract_id,
        warnings=_warnings(lease, previous, today),
    )


def _yearly_rent(lease: Lease) -> Decimal:
    return lease.rent_amount * (12 // MONTHS_PER_PERIOD[lease.payment_frequency])


def _starts_inside_protection(lease: Lease, previous: Lease | None) -> bool:
    return (
        previous is not None
        and previous.protected_end_date is not None
        and lease.start_date <= previous.protected_end_date
    )


def _warnings(lease: Lease, previous: Lease | None, today: date) -> list[LeaseWarning]:
    if lease.status not in OPEN:
        return []
    protected = lease.protected_end_date
    costs_more = previous is not None and (
        lease.currency is not previous.currency or _yearly_rent(lease) > _yearly_rent(previous)
    )
    shown = {
        LeaseWarning.PAST_AGREED_END: lease.status is LeaseStatus.ACTIVE and lease.end_date < today,
        LeaseWarning.ENDS_INSIDE_PROTECTED_PERIOD: protected is not None
        and lease.end_date < protected,
        LeaseWarning.RENT_CHANGED_INSIDE_PROTECTED_PERIOD: costs_more
        and _starts_inside_protection(lease, previous),
        LeaseWarning.REGISTRATION_NEEDED: lease.end_date > protected_end_date(lease.start_date),
    }
    return [warning for warning, applies in shown.items() if applies]


async def rent_charges(
    session: AsyncSession, organization_id: UUID, lease_id: UUID, page: PageRequest, today: date
) -> RentChargeList:
    await _find(session, organization_id, lease_id)
    balance = rent_charge_balances.c
    rows, meta = await fetch_page(
        session,
        select(RentCharge, balance.paid_amount, balance.outstanding_amount, balance.payment_status)
        .outerjoin(rent_charge_balances, balance.rent_charge_id == RentCharge.id)
        .where(RentCharge.organization_id == organization_id, RentCharge.lease_id == lease_id)
        .order_by(RentCharge.sequence),
        page,
    )
    data = [
        RentChargeOut(
            id=charge.id,
            lease_id=charge.lease_id,
            sequence=charge.sequence,
            period_start=charge.period_start,
            period_end=charge.period_end,
            due_date=charge.due_date,
            amount=charge.amount,
            currency=charge.currency,
            paid_amount=paid,
            outstanding_amount=owed,
            payment_status=status,
            is_overdue=None if owed is None else owed > 0 and charge.due_date < today,
            voided_at=charge.voided_at,
            void_reason=charge.void_reason,
        )
        for charge, paid, owed, status in rows
    ]
    return RentChargeList(data=data, meta=meta)


# ---- drafts ----


async def create(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    data: LeaseCreate,
    today: date,
) -> LeaseOut:
    lease = Lease(id=uuid4(), organization_id=landlord.organization.id, **data.model_dump())
    await _check_links(session, lease)
    return await _save_new(session, request, landlord, lease, None, today)


async def renew(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: LeaseRenew,
    today: date,
) -> LeaseOut:
    previous = await _find(session, landlord.organization.id, lease_id, lock=True)
    if previous.status not in RENEWABLE:
        raise _not_renewable()
    await _refuse_if_renewed(session, previous, drafts=True)
    copied = {
        "start_date": previous.end_date + ONE_DAY,
        "currency": previous.currency,
        "payment_frequency": previous.payment_frequency,
    }
    lease = Lease(
        id=uuid4(),
        organization_id=previous.organization_id,
        property_id=previous.property_id,
        tenant_id=previous.tenant_id,
        previous_lease_id=previous.id,
        is_seasonal=previous.is_seasonal,
        **(copied | data.model_dump(exclude_unset=True)),
    )
    await _check_links(session, lease)
    return await _save_new(session, request, landlord, lease, previous, today)


async def _save_new(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease: Lease,
    previous: Lease | None,
    today: date,
) -> LeaseOut:
    _check_terms(lease, previous)
    session.add(lease)
    await session.flush()
    renews = {"previous_lease_id": str(previous.id)} if previous else None
    await _record(session, request, landlord, "LEASE_CREATED", lease.id, renews)
    return await get(session, lease.organization_id, lease.id, today)


async def update(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: LeaseUpdate,
    today: date,
) -> LeaseOut:
    lease = await _draft(session, landlord.organization.id, lease_id)
    previous = await _previous(session, lease)
    changes = audit.apply_changes(lease, data)
    if previous:
        for field, name in (("property_id", "propertyId"), ("tenant_id", "tenantId")):
            if field in changes:
                raise _invalid(name, "SET_BY_RENEWAL")
    if changes:
        await _check_links(session, lease)
        _check_terms(lease, previous)
        if changes.keys() - {"signed_on"}:  # the contract leaves that date blank
            lease.template_version = lease.language_pair = lease.prevailing_language = None
        await session.flush()
        await _record(session, request, landlord, "LEASE_UPDATED", lease.id, changes)
    return await get(session, lease.organization_id, lease.id, today)


async def _check_links(session: AsyncSession, lease: Lease) -> None:
    """Both must exist here, and stay as they are until this request ends."""
    own = lease.organization_id
    with session.no_autoflush:
        unit = await session.scalar(
            select(Property.id)
            .where(Property.organization_id == own, Property.id == lease.property_id)
            .with_for_update(read=True)
        )
        if unit is None:
            raise not_found()
        await _check_tenant(session, lease)


async def _check_tenant(session: AsyncSession, lease: Lease) -> None:
    query = select(Tenant).where(
        Tenant.organization_id == lease.organization_id, Tenant.id == lease.tenant_id
    )
    tenant = await session.scalar(
        query.with_for_update(read=True), execution_options={"populate_existing": True}
    )
    if tenant is None:
        raise not_found()
    if tenant.archived_at is not None:
        raise _conflict("TENANT_ARCHIVED", "Restore this tenant first.")


def _check_terms(lease: Lease, previous: Lease | None) -> None:
    """Checks the dates and amounts together, and sets the protected end date."""
    _refuse_old_rent(lease.start_date, lease.signed_on)
    if lease.end_date < lease.start_date:
        raise _invalid("endDate", "BEFORE_START")
    if previous and lease.start_date <= previous.end_date:
        raise _invalid("startDate", "BEFORE_PREVIOUS_END")
    if lease.currency is Currency.LBP:
        amounts = {"rentAmount": lease.rent_amount, "finalPeriodAmount": lease.final_period_amount}
        for field, amount in amounts.items():
            if amount is not None and amount % 1:
                raise _invalid(field, "LBP_WITH_DECIMALS")
    last = _last_period(lease)
    if last.is_complete and lease.final_period_amount is not None:
        raise _refused("FINAL_PERIOD_AMOUNT_NOT_ALLOWED", "The dates fit whole payment periods.")
    if not last.is_complete and lease.final_period_amount is None:
        raise _refused(
            "FINAL_PERIOD_AMOUNT_REQUIRED",
            "The last period is shorter. Enter its amount.",
            periodStart=last.start.isoformat(),
            periodEnd=last.end.isoformat(),
        )
    if lease.is_seasonal:
        lease.protected_end_date = None
    elif previous and _starts_inside_protection(lease, previous):
        lease.protected_end_date = previous.protected_end_date
    else:
        lease.protected_end_date = protected_end_date(lease.start_date)


def _refuse_old_rent(*days: date | None) -> None:
    if any(day is not None and day <= OLD_RENT_LAST_DAY for day in days):
        raise _refused(
            "OLD_RENT_NOT_SUPPORTED",
            "Leases signed up to 23 July 1992 follow other laws, which this app doesn't cover.",
        )


def _last_period(lease: Lease) -> Period:
    *_, last = periods(lease.start_date, lease.end_date, lease.payment_frequency)
    return last


# ---- rent schedule ----


def _planned_charges(lease: Lease, charges_from: date | None) -> list[PlannedCharge]:
    return [
        PlannedCharge(
            sequence=period.sequence,
            period_start=period.start,
            period_end=period.end,
            due_date=period.start,
            amount=lease.rent_amount
            if period.is_complete or lease.final_period_amount is None
            else lease.final_period_amount,
        )
        for period in periods(lease.start_date, lease.end_date, lease.payment_frequency)
        if charges_from is None or period.start >= charges_from
    ]


async def preview_schedule(
    session: AsyncSession, organization_id: UUID, lease_id: UUID, filters: ScheduleFilters
) -> SchedulePreview:
    lease = await _find(session, organization_id, lease_id)
    _refuse_unless_draft(lease)
    charges = _planned_charges(lease, filters.charges_from)
    total = sum((charge.amount for charge in charges), ZERO)
    return SchedulePreview(currency=lease.currency, total=total, charges=charges)


# ---- actions ----


async def activate(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: LeaseActivate,
    today: date,
) -> LeaseOut:
    lease = await _draft(session, landlord.organization.id, lease_id)
    signed_on = data.signed_on or lease.signed_on
    if signed_on is None:
        raise _refused("LEASE_SIGNATURE_DATE_REQUIRED", "Enter the date it was signed.")
    if signed_on > today:
        raise _invalid("signedOn", "IN_FUTURE")
    _refuse_old_rent(signed_on)
    previous = await _previous(session, lease)
    if previous and previous.status not in RENEWABLE:
        raise _not_renewable()
    await session.execute(select(Property.id).where(_is_property_of(lease)).with_for_update())
    await _check_tenant(session, lease)
    await _refuse_if_occupied(session, lease, today)

    lease.status = LeaseStatus.ACTIVE
    lease.signed_on = signed_on
    try:
        await session.flush()
    except IntegrityError as error:
        if "leases_no_overlap" in str(error.orig):
            raise _conflict(
                "LEASE_DATES_OVERLAP", "Another lease on this property covers some of these dates."
            ) from error
        raise
    charges = _planned_charges(lease, data.charges_from)
    session.add_all(
        RentCharge(
            organization_id=lease.organization_id,
            lease_id=lease.id,
            currency=lease.currency,
            **charge.model_dump(),
        )
        for charge in charges
    )
    await session.flush()
    first = {"charges_from": data.charges_from.isoformat()} if data.charges_from else {}
    await _record(
        session,
        request,
        landlord,
        "LEASE_ACTIVATED",
        lease.id,
        {"signed_on": signed_on.isoformat(), "charges": len(charges), **first},
    )
    for ended in await end_renewed_leases(session, lease.organization_id, today, lease.id):
        await _record(session, request, landlord, "LEASE_ENDED", ended, {"by_renewal": True})
    return await _after_change(session, lease, today)


async def _refuse_if_occupied(session: AsyncSession, lease: Lease, today: date) -> None:
    """The overlap rule compares agreed dates, so it misses a tenant who stayed beyond them."""
    stayed = select(Lease.id).where(
        Lease.organization_id == lease.organization_id,
        Lease.property_id == lease.property_id,
        Lease.status == LeaseStatus.ACTIVE,
        Lease.end_date < today,
        Lease.start_date < lease.start_date,
        Lease.id != lease.id,
    )
    if lease.previous_lease_id:
        stayed = stayed.where(Lease.id != lease.previous_lease_id)
    if other := await session.scalar(stayed.limit(1)):
        raise _conflict(
            "PROPERTY_STILL_OCCUPIED",
            "An earlier lease is past its end but was never ended.",
            leaseId=str(other),
        )


async def end(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: LeaseEnd,
    today: date,
) -> LeaseOut:
    lease = await _active(session, landlord.organization.id, lease_id)
    if today < lease.end_date:
        raise _conflict("LEASE_NOT_YET_ENDED", "Its agreed end hasn't been reached.")
    # On the last day of the protection, nothing of it is left to give up.
    _confirm_protection(lease, today, confirmed=data.confirm_protected_period)
    lease.status = LeaseStatus.ENDED
    await session.flush()
    await _record(session, request, landlord, "LEASE_ENDED", lease.id)
    return await _after_change(session, lease, today)


async def terminate(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: LeaseTerminate,
    today: date,
) -> LeaseOut:
    lease = await _active(session, landlord.organization.id, lease_id)
    last_day = data.terminated_on
    if last_day > today:
        raise _invalid("terminatedOn", "IN_FUTURE")
    if last_day < lease.start_date:
        raise _invalid("terminatedOn", "BEFORE_START")
    if last_day >= lease.end_date:
        raise _conflict("LEASE_PAST_END", "Its agreed end was reached. End it instead.")
    await _refuse_if_renewed(session, lease)
    _confirm_protection(lease, last_day, confirmed=data.confirm_protected_period)
    lease.status = LeaseStatus.TERMINATED
    lease.terminated_on = last_day
    await session.flush()
    await _void_charges(session, lease, data.reason, after=last_day)
    details = {"terminated_on": last_day.isoformat(), "reason": data.reason}
    await _record(session, request, landlord, "LEASE_TERMINATED", lease.id, details)
    return await _after_change(session, lease, today)


def _confirm_protection(lease: Lease, last_day: date, *, confirmed: bool) -> None:
    protected = lease.protected_end_date
    if protected is not None and last_day < protected and not confirmed:
        raise _conflict(
            "PROTECTED_PERIOD_CONFIRMATION_REQUIRED",
            "The tenant is still protected. Confirm that the lease really ends.",
            protectedEndDate=protected.isoformat(),
        )


async def cancel(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: LeaseCancel,
    today: date,
) -> LeaseOut:
    lease = await _find(session, landlord.organization.id, lease_id, lock=True)
    if lease.status not in OPEN:
        raise _conflict("LEASE_NOT_CANCELLABLE", "Only a draft or an active lease.")
    await _refuse_if_renewed(session, lease)
    if await _has_payments(session, lease):
        raise _conflict("LEASE_HAS_PAYMENTS", "Void its payments first, or terminate it.")
    previous = await _previous(session, lease)
    lease.status = LeaseStatus.CANCELLED
    await session.flush()
    await _void_charges(session, lease, data.reason)
    await _record(session, request, landlord, "LEASE_CANCELLED", lease.id, {"reason": data.reason})
    if previous and previous.ended_by_renewal:
        previous.status, previous.ended_by_renewal = LeaseStatus.ACTIVE, False
        await session.flush()
        await _record(session, request, landlord, "LEASE_REOPENED", previous.id)
    return await _after_change(session, lease, today)


async def _has_payments(session: AsyncSession, lease: Lease) -> bool:
    """Paid under this lease, or with money left over from another one."""
    direct = select(Payment.id).where(Payment.lease_id == lease.id, Payment.voided_at.is_(None))
    allocated = (
        select(PaymentAllocation.id)
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(RentCharge, RentCharge.id == PaymentAllocation.rent_charge_id)
        .where(
            RentCharge.lease_id == lease.id,
            RentCharge.voided_at.is_(None),
            Payment.voided_at.is_(None),
        )
    )
    return bool(await session.scalar(select(sa.or_(direct.exists(), allocated.exists()))))


async def _void_charges(
    session: AsyncSession, lease: Lease, reason: str, after: date | None = None
) -> None:
    charges = sa.update(RentCharge).where(
        RentCharge.organization_id == lease.organization_id,
        RentCharge.lease_id == lease.id,
        RentCharge.voided_at.is_(None),
    )
    if after:
        charges = charges.where(RentCharge.period_start > after)
    await session.execute(
        charges.values(voided_at=datetime.now(UTC), void_reason=reason),
        execution_options={"synchronize_session": False},
    )


async def make_contract(
    session: AsyncSession,
    storage: Storage,
    printer: Printer,
    request: Request,
    landlord: LandlordAccount,
    lease_id: UUID,
    data: ContractRequest,
) -> DocumentOut:
    lease = await _draft(session, landlord.organization.id, lease_id)
    unit = await session.scalar(select(Property).where(_is_property_of(lease)))
    tenant = await session.scalar(
        select(Tenant).where(
            Tenant.organization_id == lease.organization_id, Tenant.id == lease.tenant_id
        )
    )
    if unit is None or tenant is None:  # the database doesn't allow this
        raise RuntimeError("A lease without a property or tenant")
    contract = lease_v1.Contract(
        lease, unit, tenant, _lessor(unit, landlord), last_period=_last_period(lease)
    )
    page = lease_v1.render(contract, data.language_pair, data.prevailing_language)
    document = await save_generated(
        session,
        storage,
        landlord,
        DocumentType.LEASE_CONTRACT,
        f"lease-{lease.start_date.isoformat()}.pdf",
        await printer.pdf(page),
        lease_id=lease.id,
    )
    lease.template_version = lease_v1.VERSION
    lease.language_pair = data.language_pair
    lease.prevailing_language = data.prevailing_language
    await session.flush()
    details = {"document_id": str(document.id), "template_version": lease_v1.VERSION}
    await _record(session, request, landlord, "LEASE_CONTRACT_CREATED", lease.id, details)
    return document


def _lessor(unit: Property, landlord: LandlordAccount) -> lease_v1.Lessor:
    agency = landlord.organization
    if unit.owner_name is None:
        return lease_v1.Lessor(agency.name, agency.name_ar, agency.phone)
    return lease_v1.Lessor(
        unit.owner_name, unit.owner_name_ar, unit.owner_phone, agency.name, agency.name_ar
    )


# ---- shared ----


async def _find(
    session: AsyncSession, organization_id: UUID, lease_id: UUID, *, lock: bool = False
) -> Lease:
    query = select(Lease).where(Lease.organization_id == organization_id, Lease.id == lease_id)
    lease: Lease | None = await session.scalar(query.with_for_update() if lock else query)
    if lease is None:
        raise not_found()
    return lease


async def _draft(session: AsyncSession, organization_id: UUID, lease_id: UUID) -> Lease:
    lease = await _find(session, organization_id, lease_id, lock=True)
    _refuse_unless_draft(lease)
    return lease


def _refuse_unless_draft(lease: Lease) -> None:
    if lease.status is not LeaseStatus.DRAFT:
        raise _conflict("LEASE_NOT_DRAFT", "Only for a draft.")


async def _active(session: AsyncSession, organization_id: UUID, lease_id: UUID) -> Lease:
    lease = await _find(session, organization_id, lease_id, lock=True)
    if lease.status is not LeaseStatus.ACTIVE:
        raise _conflict("LEASE_NOT_ACTIVE", "Only for an active lease.")
    return lease


async def _previous(session: AsyncSession, lease: Lease) -> Lease | None:
    if lease.previous_lease_id is None:
        return None
    return await _find(session, lease.organization_id, lease.previous_lease_id, lock=True)


def _not_renewable() -> ApiError:
    return _conflict("LEASE_NOT_RENEWABLE", "Only an active or ended lease can be renewed.")


async def _refuse_if_renewed(session: AsyncSession, lease: Lease, *, drafts: bool = False) -> None:
    """A draft renewal doesn't stop anything, except making a second one."""
    ignored: Iterable[LeaseStatus] = [LeaseStatus.CANCELLED]
    if not drafts:
        ignored = [LeaseStatus.CANCELLED, LeaseStatus.DRAFT]
    renewal = await session.scalar(
        select(Lease.id).where(
            Lease.organization_id == lease.organization_id,
            Lease.previous_lease_id == lease.id,
            Lease.status.not_in(ignored),
        )
    )
    if renewal is not None:
        raise _conflict("LEASE_ALREADY_RENEWED", "Cancel its renewal first.", leaseId=str(renewal))


def _is_property_of(lease: Lease) -> sa.ColumnElement[bool]:
    return sa.and_(
        Property.organization_id == lease.organization_id, Property.id == lease.property_id
    )


async def _after_change(session: AsyncSession, lease: Lease, today: date) -> LeaseOut:
    await sync_property_status(session, lease.organization_id, today, lease.property_id)
    return await get(session, lease.organization_id, lease.id, today)


async def _record(
    session: AsyncSession,
    request: Request,
    landlord: LandlordAccount,
    action: str,
    lease_id: UUID,
    changes: Mapping[str, object] | None = None,
) -> None:
    await audit.record(
        session,
        request,
        organization_id=landlord.organization.id,
        actor_user_id=landlord.user.id,
        action=action,
        entity_type="lease",
        entity_id=lease_id,
        changes=None if changes is None else dict(changes),
    )
