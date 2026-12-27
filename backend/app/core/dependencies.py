"""FastAPI dependency injection: auth, rate limiting, pagination."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, Header, HTTPException, Query, Request, status
from jose import JWTError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AuthenticationError, AuthorisationError, RateLimitError
from app.core.security import decode_token, verify_api_key
from app.database.base import get_db
from app.models.core import APIKey, Organisation, OrganisationMembership, User


# ── Token auth ─────────────────────────────────────────────────────────────────

async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
) -> User:
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
    if not token:
        raise AuthenticationError("Bearer token required.")
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise AuthenticationError("Invalid token type.")
        user_id: str = payload.get("sub")
        if not user_id:
            raise AuthenticationError("Token missing subject.")
    except JWTError:
        raise AuthenticationError("Token invalid or expired.")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise AuthenticationError("User not found or inactive.")
    return user


# ── API key auth ───────────────────────────────────────────────────────────────

async def get_api_key_principal(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_api_key: Optional[str] = Header(default=None),
) -> APIKey:
    """Resolve and validate an API key. Updates last_used_at and usage_count."""
    if not x_api_key:
        raise AuthenticationError("X-API-Key header required.")

    import hashlib
    key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()

    result = await db.execute(
        select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True)
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise AuthenticationError("Invalid or revoked API key.")

    if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
        raise AuthenticationError("API key has expired.")

    # Update usage tracking (non-blocking best-effort)
    await db.execute(
        update(APIKey)
        .where(APIKey.id == api_key.id)
        .values(
            last_used_at=datetime.now(timezone.utc),
            usage_count=APIKey.usage_count + 1,
        )
    )

    return api_key


# ── Organisation context ───────────────────────────────────────────────────────

async def get_current_organisation(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    org_id: Optional[str] = Header(default=None, alias="X-Organisation-Id"),
) -> Organisation:
    """Resolve the organisation from the X-Organisation-Id header for JWT-authenticated requests."""
    if not org_id:
        # Fall back to first membership
        result = await db.execute(
            select(OrganisationMembership)
            .where(OrganisationMembership.user_id == current_user.id)
            .limit(1)
        )
        membership = result.scalar_one_or_none()
        if not membership:
            raise AuthorisationError("User has no organisation membership.")
        org_id = membership.organisation_id

    result = await db.execute(
        select(Organisation).where(Organisation.id == org_id, Organisation.is_active == True)
    )
    org = result.scalar_one_or_none()
    if not org:
        raise AuthorisationError("Organisation not found or inactive.")

    # Confirm membership
    result = await db.execute(
        select(OrganisationMembership).where(
            OrganisationMembership.organisation_id == org_id,
            OrganisationMembership.user_id == current_user.id,
        )
    )
    if not result.scalar_one_or_none():
        raise AuthorisationError("You are not a member of this organisation.")

    return org


async def get_org_from_api_key(
    db: AsyncSession = Depends(get_db),
    api_key: APIKey = Depends(get_api_key_principal),
) -> Organisation:
    result = await db.execute(
        select(Organisation).where(
            Organisation.id == api_key.organisation_id, Organisation.is_active == True
        )
    )
    org = result.scalar_one_or_none()
    if not org:
        raise AuthorisationError("Organisation not found.")
    return org


# ── Combined auth (JWT or API key) ─────────────────────────────────────────────

class AuthContext:
    """Resolved principal — either a User (JWT) or an APIKey."""

    def __init__(
        self,
        organisation: Organisation,
        user: Optional[User] = None,
        api_key: Optional[APIKey] = None,
    ):
        self.organisation = organisation
        self.user = user
        self.api_key = api_key

    @property
    def actor_id(self) -> str:
        return self.user.id if self.user else self.api_key.id

    @property
    def actor_type(self) -> str:
        return "user" if self.user else "api_key"

    def has_permission(self, permission: str) -> bool:
        if self.user:
            return True  # JWT users have full access within their org
        if self.api_key:
            perms = self.api_key.permissions or []
            return permission in perms or "*" in perms
        return False


async def get_auth_context(
    request: Request,
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
    x_organisation_id: Optional[str] = Header(default=None, alias="X-Organisation-Id"),
) -> AuthContext:
    """Accept either Bearer JWT or X-API-Key."""
    if authorization and authorization.startswith("Bearer "):
        user = await get_current_user(request, db, authorization)
        # Resolve org
        if x_organisation_id:
            result = await db.execute(
                select(Organisation).where(
                    Organisation.id == x_organisation_id, Organisation.is_active == True
                )
            )
            org = result.scalar_one_or_none()
        else:
            result = await db.execute(
                select(OrganisationMembership)
                .where(OrganisationMembership.user_id == user.id)
                .limit(1)
            )
            m = result.scalar_one_or_none()
            if not m:
                raise AuthorisationError("User has no organisation.")
            result = await db.execute(
                select(Organisation).where(Organisation.id == m.organisation_id)
            )
            org = result.scalar_one_or_none()
        if not org:
            raise AuthorisationError("Organisation not found.")
        return AuthContext(organisation=org, user=user)

    elif x_api_key:
        import hashlib
        key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()
        result = await db.execute(
            select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True)
        )
        api_key_obj = result.scalar_one_or_none()
        if not api_key_obj:
            raise AuthenticationError("Invalid or revoked API key.")
        if api_key_obj.expires_at and api_key_obj.expires_at < datetime.now(timezone.utc):
            raise AuthenticationError("API key has expired.")
        result = await db.execute(
            select(Organisation).where(Organisation.id == api_key_obj.organisation_id)
        )
        org = result.scalar_one_or_none()
        if not org:
            raise AuthorisationError("Organisation not found.")
        # Update usage
        await db.execute(
            update(APIKey)
            .where(APIKey.id == api_key_obj.id)
            .values(
                last_used_at=datetime.now(timezone.utc),
                usage_count=APIKey.usage_count + 1,
            )
        )
        return AuthContext(organisation=org, api_key=api_key_obj)

    raise AuthenticationError("Authentication required (Bearer token or X-API-Key).")


# ── Pagination ─────────────────────────────────────────────────────────────────

class PaginationParams:
    def __init__(
        self,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ):
        self.page = page
        self.page_size = page_size
        self.offset = (page - 1) * page_size
