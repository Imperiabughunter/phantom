"""Schemas for core domain: auth, organisations, applications, API keys."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


# ── Auth ───────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


# ── Organisation ───────────────────────────────────────────────────────────────

class OrganisationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=255, pattern=r"^[a-z0-9\-]+$")
    description: Optional[str] = None


class OrganisationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None


class OrganisationResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── User ───────────────────────────────────────────────────────────────────────

class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Application ────────────────────────────────────────────────────────────────

class ApplicationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    environment: str = Field(default="production", pattern=r"^(production|staging|development)$")


class ApplicationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    environment: Optional[str] = None
    is_active: Optional[bool] = None


class ApplicationResponse(BaseModel):
    id: str
    organisation_id: str
    name: str
    description: Optional[str]
    environment: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── API Key ────────────────────────────────────────────────────────────────────

class APIKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    application_id: str
    permissions: List[str] = Field(default_factory=list)
    expires_at: Optional[datetime] = None


class APIKeyResponse(BaseModel):
    id: str
    organisation_id: str
    application_id: str
    name: str
    key_prefix: str
    permissions: List[str]
    is_active: bool
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    usage_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class APIKeyCreatedResponse(BaseModel):
    """Returned only once at creation time — includes the full plaintext key."""
    id: str
    organisation_id: str
    application_id: str
    name: str
    key_prefix: str
    permissions: List[str]
    is_active: bool
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    usage_count: int
    created_at: datetime
    plaintext_key: str = ""

    model_config = {"from_attributes": True}


class APIKeyRotateResponse(BaseModel):
    id: str
    plaintext_key: str
    message: str


# ── Audit Log ─────────────────────────────────────────────────────────────────

class AuditLogResponse(BaseModel):
    id: str
    organisation_id: Optional[str]
    actor_id: Optional[str]
    actor_type: str
    action: str
    target_type: Optional[str]
    target_id: Optional[str]
    context: dict
    ip_address: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Background Job ─────────────────────────────────────────────────────────────

class BackgroundJobResponse(BaseModel):
    id: str
    job_type: str
    status: str
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error: Optional[str]

    model_config = {"from_attributes": True}
