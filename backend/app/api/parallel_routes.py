"""PARALLEL API routes: file submission and analysis jobs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, PaginationParams, get_auth_context
from app.database.base import get_db
from app.schemas.parallel import (
    AnalysisJobCreate, AnalysisJobResponse, AnalysisReportResponse,
    FileSubmitResponse,
)
from app.services import parallel as parallel_service

router = APIRouter(prefix="/api/v1/parallel", tags=["parallel"])


def _ip(request: Request):
    return request.client.host if request.client else None


@router.post("/files", response_model=FileSubmitResponse, status_code=201)
async def submit_file(
    request: Request,
    file: UploadFile = File(...),
    investigation_id: str | None = None,
    incident_id: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    app_id = ctx.api_key.application_id if ctx.api_key else None
    return await parallel_service.submit_file(
        db, ctx.organisation.id, file.filename or "unnamed", content,
        ctx.actor_id, ctx.actor_type,
        app_id=app_id, investigation_id=investigation_id, incident_id=incident_id,
        upload_ip=_ip(request),
    )


@router.get("/files/{file_id}", response_model=FileSubmitResponse)
async def get_file(
    file_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await parallel_service.get_file(db, ctx.organisation.id, file_id)


@router.post("/jobs", response_model=AnalysisJobResponse, status_code=201)
async def create_analysis_job(
    data: AnalysisJobCreate,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await parallel_service.create_analysis_job(
        db, ctx.organisation.id, data, ctx.actor_id, ctx.actor_type
    )


@router.get("/jobs", response_model=dict)
async def list_jobs(
    pagination: PaginationParams = Depends(),
    status: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    jobs, total = await parallel_service.list_jobs(
        db, ctx.organisation.id, pagination.offset, pagination.page_size, status
    )
    return {
        "items": [AnalysisJobResponse.model_validate(j) for j in jobs],
        "total": total, "page": pagination.page, "page_size": pagination.page_size,
    }


@router.get("/jobs/{job_id}", response_model=AnalysisJobResponse)
async def get_job(
    job_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await parallel_service.get_job(db, ctx.organisation.id, job_id)


@router.get("/reports/{report_id}", response_model=AnalysisReportResponse)
async def get_report(
    report_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    return await parallel_service.get_report(db, ctx.organisation.id, report_id)
