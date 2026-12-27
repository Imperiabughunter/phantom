"""Organisation and application management service."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.exceptions import ConflictError, NotFoundError, AuthorisationError
from app.core.security import (
    generate_api_key, hash_api_key, mask_api_key,
)
from app.models.core import (
    APIKey, Application, Organisation, OrganisationMembership, User,
)
from app.schemas.core import (
    APIKeyCreate, APIKeyCreatedResponse, ApplicationCreate,
    OrganisationCreate, OrganisationUpdate,
)


# ── Organisations ──────────────────────────────────────────────────────────────

async def create_organisation(
    db: AsyncSession, data: OrganisationCreate, owner: User, ip: str | None = None
) -> Organisation:
    result = await db.execute(select(Organisation).where(Organisation.slug == data.slug))
    if result.scalar_one_or_none():
        raise ConflictError(f"Slug '{data.slug}' is already in use.")

    org = Organisation(name=data.name, slug=data.slug, description=data.description)
    db.add(org)
    await db.flush()

    membership = OrganisationMembership(
        organisation_id=org.id, user_id=owner.id, role="owner"
    )
    db.add(membership)
    await db.flush()

    # Seed default detection rules so SENTINEL can score events immediately
    from app.services.sentinel import ensure_system_rules
    await ensure_system_rules(db, org.id)

    await audit(db, "organisation.created", actor_type="user", actor_id=owner.id,
                organisation_id=org.id, target_type="organisation", target_id=org.id,
                ip_address=ip)
    return org


async def get_user_organisations(db: AsyncSession, user: User) -> list[Organisation]:
    result = await db.execute(
        select(Organisation)
        .join(OrganisationMembership, Organisation.id == OrganisationMembership.organisation_id)
        .where(OrganisationMembership.user_id == user.id, Organisation.is_active == True)
    )
    return list(result.scalars().all())


async def update_organisation(
    db: AsyncSession, org: Organisation, data: OrganisationUpdate,
    actor_id: str, ip: str | None = None,
) -> Organisation:
    if data.name is not None:
        org.name = data.name
    if data.description is not None:
        org.description = data.description
    await db.flush()
    await audit(db, "organisation.updated", actor_type="user", actor_id=actor_id,
                organisation_id=org.id, target_type="organisation", target_id=org.id,
                ip_address=ip)
    return org


# ── Applications ───────────────────────────────────────────────────────────────

async def create_application(
    db: AsyncSession, org: Organisation, data: ApplicationCreate,
    actor_id: str, ip: str | None = None,
) -> Application:
    app = Application(
        organisation_id=org.id,
        name=data.name,
        description=data.description,
        environment=data.environment,
    )
    db.add(app)
    await db.flush()
    await audit(db, "application.created", actor_type="user", actor_id=actor_id,
                organisation_id=org.id, target_type="application", target_id=app.id,
                ip_address=ip)
    return app


async def get_application(db: AsyncSession, org_id: str, app_id: str) -> Application:
    result = await db.execute(
        select(Application).where(
            Application.id == app_id, Application.organisation_id == org_id
        )
    )
    app = result.scalar_one_or_none()
    if not app:
        raise NotFoundError("Application not found.")
    return app


async def list_applications(db: AsyncSession, org_id: str) -> list[Application]:
    result = await db.execute(
        select(Application).where(Application.organisation_id == org_id)
    )
    return list(result.scalars().all())


# ── API Keys ───────────────────────────────────────────────────────────────────

async def create_api_key(
    db: AsyncSession, org: Organisation, data: APIKeyCreate,
    actor_id: str, ip: str | None = None,
) -> tuple[APIKey, str]:
    """Returns (APIKey model, plaintext_key). Plaintext returned only once."""
    # Verify application belongs to org
    result = await db.execute(
        select(Application).where(
            Application.id == data.application_id,
            Application.organisation_id == org.id,
        )
    )
    if not result.scalar_one_or_none():
        raise NotFoundError("Application not found in this organisation.")

    plaintext = generate_api_key()
    key_hash = hash_api_key(plaintext)
    prefix = plaintext[:8]  # "phx_" + 4 chars

    api_key = APIKey(
        organisation_id=org.id,
        application_id=data.application_id,
        name=data.name,
        key_hash=key_hash,
        key_prefix=prefix,
        permissions=data.permissions,
        expires_at=data.expires_at,
    )
    db.add(api_key)
    await db.flush()

    await audit(db, "api_key.created", actor_type="user", actor_id=actor_id,
                organisation_id=org.id, target_type="api_key", target_id=api_key.id,
                context={"name": data.name, "application_id": data.application_id},
                ip_address=ip)
    return api_key, plaintext


async def revoke_api_key(
    db: AsyncSession, org_id: str, key_id: str,
    actor_id: str, ip: str | None = None,
) -> APIKey:
    result = await db.execute(
        select(APIKey).where(APIKey.id == key_id, APIKey.organisation_id == org_id)
    )
    key = result.scalar_one_or_none()
    if not key:
        raise NotFoundError("API key not found.")
    key.is_active = False
    await db.flush()
    await audit(db, "api_key.revoked", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="api_key", target_id=key_id,
                ip_address=ip)
    return key


async def rotate_api_key(
    db: AsyncSession, org_id: str, key_id: str,
    actor_id: str, ip: str | None = None,
) -> tuple[APIKey, str]:
    result = await db.execute(
        select(APIKey).where(APIKey.id == key_id, APIKey.organisation_id == org_id)
    )
    key = result.scalar_one_or_none()
    if not key:
        raise NotFoundError("API key not found.")

    plaintext = generate_api_key()
    key.key_hash = hash_api_key(plaintext)
    key.key_prefix = plaintext[:8]
    key.usage_count = 0
    key.last_used_at = None
    key.is_active = True
    await db.flush()

    await audit(db, "api_key.rotated", actor_type="user", actor_id=actor_id,
                organisation_id=org_id, target_type="api_key", target_id=key_id,
                ip_address=ip)
    return key, plaintext


async def list_api_keys(db: AsyncSession, org_id: str, app_id: str | None = None) -> list[APIKey]:
    q = select(APIKey).where(APIKey.organisation_id == org_id)
    if app_id:
        q = q.where(APIKey.application_id == app_id)
    result = await db.execute(q)
    return list(result.scalars().all())
