"""Who is asking, and may they? See docs/api.md, section 3."""

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import Session, set_context
from app.core.errors import ApiError
from app.models import Organization, User
from app.models.enums import AccountStatus, Role

ALGORITHMS = ["ES256", "RS256"]


class SigningKeys:
    """Supabase's public keys, kept for ten minutes."""

    MIN_SECONDS_BETWEEN_REFRESHES = 30

    def __init__(self, url: str) -> None:
        self._client = jwt.PyJWKClient(url, lifespan=600, timeout=5)
        self._refreshed_at = float("-inf")

    def get(self, key_id: str) -> jwt.PyJWK | None:
        key = self._find(key_id, refresh=False)
        # A new key may have been published, but tokens with made-up key IDs
        # must not make the API call Supabase each time.
        if key is None and time.monotonic() - self._refreshed_at > (
            self.MIN_SECONDS_BETWEEN_REFRESHES
        ):
            self._refreshed_at = time.monotonic()
            key = self._find(key_id, refresh=True)
        return key

    def _find(self, key_id: str, *, refresh: bool) -> jwt.PyJWK | None:
        keys = self._client.get_jwk_set(refresh=refresh).keys
        return next((key for key in keys if key.key_id == key_id), None)


@lru_cache
def get_signing_keys() -> SigningKeys:
    return SigningKeys(f"{get_settings().auth_issuer}/.well-known/jwks.json")


@dataclass(frozen=True)
class Identity:
    """A verified Supabase login. It may not have an account in the app yet."""

    user_id: UUID
    email: str


@dataclass(frozen=True)
class Account:
    user: User
    organization: Organization | None


@dataclass(frozen=True)
class LandlordAccount:
    user: User
    organization: Organization


def _not_authenticated() -> ApiError:
    return ApiError(HTTPStatus.UNAUTHORIZED, "NOT_AUTHENTICATED", "Sign in first.")


def _forbidden(code: str, message: str) -> ApiError:
    return ApiError(HTTPStatus.FORBIDDEN, code, message)


async def get_identity(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
    keys: Annotated[SigningKeys, Depends(get_signing_keys)],
) -> Identity:
    if credentials is None:
        raise _not_authenticated()
    try:
        header = jwt.get_unverified_header(credentials.credentials)
        key = await run_in_threadpool(keys.get, str(header.get("kid")))
        if key is None:
            raise _not_authenticated()
        claims = jwt.decode(
            credentials.credentials,
            key,
            algorithms=ALGORITHMS,
            audience="authenticated",
            issuer=get_settings().auth_issuer,
            leeway=10,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        return Identity(user_id=UUID(claims["sub"]), email=str(claims.get("email") or ""))
    except jwt.PyJWKClientError as error:
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE, "AUTH_UNAVAILABLE", "Sign-in can't be checked."
        ) from error
    except (jwt.PyJWTError, ValueError) as error:
        raise _not_authenticated() from error


CurrentIdentity = Annotated[Identity, Depends(get_identity)]


async def get_account(identity: CurrentIdentity, session: Session) -> Account:
    """Role and organization come from the database, so a change applies to the next request."""
    await set_context(session, user_id=identity.user_id)
    user = await session.scalar(select(User).where(User.id == identity.user_id))
    if user is None:
        raise _forbidden("ACCOUNT_SETUP_REQUIRED", "This login has no account yet.")
    if user.status is not AccountStatus.ACTIVE:
        raise _forbidden("ACCOUNT_SUSPENDED", "This account is suspended.")

    await set_context(
        session, user_id=user.id, organization_id=user.organization_id, role=user.role
    )
    organization = None
    if user.organization_id is not None:
        organization = await session.scalar(
            select(Organization).where(Organization.id == user.organization_id)
        )
    return Account(user, organization)


CurrentAccount = Annotated[Account, Depends(get_account)]


async def get_active_account(account: CurrentAccount) -> Account:
    organization = account.organization
    if organization is not None and organization.status is not AccountStatus.ACTIVE:
        raise _forbidden("ORGANIZATION_SUSPENDED", "This organization is suspended.")
    return account


ActiveAccount = Annotated[Account, Depends(get_active_account)]


def _require(role: Role) -> Callable[[ActiveAccount], Awaitable[Account]]:
    async def check(account: ActiveAccount) -> Account:
        if account.user.role is not role:
            raise _forbidden("ROLE_NOT_ALLOWED", "Your role can't do this.")
        return account

    return check


async def get_landlord(
    account: Annotated[Account, Depends(_require(Role.LANDLORD))],
) -> LandlordAccount:
    if account.organization is None:  # the database doesn't allow this
        raise RuntimeError("A landlord without an organization")
    return LandlordAccount(account.user, account.organization)


Landlord = Annotated[LandlordAccount, Depends(get_landlord)]
