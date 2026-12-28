from fastapi import APIRouter

from app.core.auth import Account, ActiveAccount, CurrentAccount
from app.core.database import Session
from app.modules.accounts.schemas import Me, MeUpdate, MyOrganization

router = APIRouter(tags=["account"])


def _me(account: Account) -> Me:
    organization = account.organization
    return Me(
        id=account.user.id,
        role=account.user.role,
        full_name=account.user.full_name,
        email=account.user.email,
        phone=account.user.phone,
        locale=account.user.locale,
        organization=organization and MyOrganization.model_validate(organization),
    )


@router.get("/me")
async def get_me(account: CurrentAccount) -> Me:
    return _me(account)


@router.patch("/me")
async def update_me(changes: MeUpdate, account: ActiveAccount, session: Session) -> Me:
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(account.user, field, value)
    await session.flush()
    return _me(account)
