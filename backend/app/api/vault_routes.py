"""VAULT API routes: evidence management."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.vault import (
    EvidenceAccessRecordResponse, EvidenceCreate, EvidenceResponse,
    EvidenceVerifyResponse,
)
from app.services import vault as vault_service

router = APIRouter(prefix="/api/v1/vault", tags=["vault"])


def _ip(request: Request):
    return request.client.host if request.client else None


@router.post("/evidence", response_model=EvidenceResponse, status_code=201)
async def create_evidence(
    request: Request,
    title: str = Form(...),
    evidence_type: str = Form(...),
    source: str = Form(...),
    description: Optional[str] = Form(None),
    collection_method: str = Form("api_submission"),
    investigation_id: Optional[str] = Form(None),
    incident_id: Optional[str] = Form(None),
    event_id: Optional[str] = Form(None),
    file_id: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    content = None
    if file is not None:
        content = await file.read()

    data = EvidenceCreate(
        evidence_type=evidence_type,
        title=title,
        description=description,
        source=source,
        collection_method=collection_method,
        investigation_id=investigation_id,
        incident_id=incident_id,
        event_id=event_id,
        file_id=file_id,
        metadata={},
        tags=[],
    )
    return await vault_service.store_evidence(
        db, ctx.organisation.id, data, ctx.actor_id, ctx.actor_type,
        file_content=content, ip=_ip(request),
    )


@router.get("/evidence", response_model=dict)
async def list_evidence(
    pagination: PaginationParams = Depends(),
    investigation_id: Optional[str] = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    evidence, total = await vault_service.list_evidence(
        db, ctx.organisation.id, investigation_id,
        pagination.offset, pagination.page_size,
    )
    return {
        "items": [EvidenceResponse.model_validate(e) for e in evidence],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/evidence/{evidence_id}", response_model=EvidenceResponse)
async def get_evidence(
    evidence_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await vault_service.get_evidence(db, ctx.organisation.id, evidence_id)


@router.post("/evidence/{evidence_id}/verify", response_model=EvidenceVerifyResponse)
async def verify_evidence(
    evidence_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await vault_service.verify_evidence(
        db, ctx.organisation.id, evidence_id, ctx.actor_id, ctx.actor_type,
        _ip(request),
    )


@router.get("/evidence/{evidence_id}/history",
            response_model=list[EvidenceAccessRecordResponse])
async def get_evidence_history(
    evidence_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await vault_service.get_evidence_history(
        db, ctx.organisation.id, evidence_id
    )


@router.get("/investigations/{investigation_id}/evidence", response_model=dict)
async def get_investigation_evidence(
    investigation_id: str,
    pagination: PaginationParams = Depends(),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    evidence, total = await vault_service.list_evidence(
        db, ctx.organisation.id, investigation_id,
        pagination.offset, pagination.page_size,
    )
    return {
        "items": [EvidenceResponse.model_validate(e) for e in evidence],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }
