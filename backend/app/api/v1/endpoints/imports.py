from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models import BillingImportJob
from app.schemas.billing import (
    CsvPreviewResponse,
    DemoResetResponse,
    DemoSeedResponse,
    ImportJobResponse,
)
from app.services.csv_import_service import ingest_billing_csv, preview_billing_csv
from app.services.demo_seed_service import reset_demo_dataset, seed_demo_dataset

router = APIRouter(tags=["Billing Imports & Demo Data"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/imports/csv/preview", response_model=CsvPreviewResponse)
async def csv_preview(
    file: UploadFile = File(...),
    _ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
) -> CsvPreviewResponse:
    raw = await file.read()
    return preview_billing_csv(
        file.filename or "upload.csv",
        raw,
        max_mb=get_settings().MAX_CSV_UPLOAD_MB,
    )


@router.post("/imports/csv", response_model=ImportJobResponse, status_code=201)
async def csv_upload(
    request: Request,
    file: UploadFile = File(...),
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    raw = await file.read()
    job = ingest_billing_csv(
        db,
        org_id=ctx.org.id,
        user_id=ctx.user.id,
        file_name=file.filename or "upload.csv",
        raw_bytes=raw,
        max_mb=get_settings().MAX_CSV_UPLOAD_MB,
        ip_address=_client_ip(request),
    )
    return ImportJobResponse.model_validate(job)


@router.get("/imports", response_model=list[ImportJobResponse])
def list_imports(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[ImportJobResponse]:
    jobs = db.scalars(
        select(BillingImportJob)
        .where(BillingImportJob.org_id == ctx.org.id)
        .order_by(BillingImportJob.created_at.desc())
        .limit(50)
    ).all()
    return [ImportJobResponse.model_validate(j) for j in jobs]


@router.get("/imports/{job_id}", response_model=ImportJobResponse)
def get_import_job(
    job_id: UUID,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ImportJobResponse:
    job = db.scalar(
        select(BillingImportJob).where(
            BillingImportJob.id == job_id, BillingImportJob.org_id == ctx.org.id
        )
    )
    if job is None:
        raise NotFoundError("Import job not found.")
    return ImportJobResponse.model_validate(job)


@router.post("/demo/seed", response_model=DemoSeedResponse, status_code=201)
def seed_demo(
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> DemoSeedResponse:
    return seed_demo_dataset(
        db, org_id=ctx.org.id, user_id=ctx.user.id, ip_address=_client_ip(request)
    )


@router.delete("/demo/reset", response_model=DemoResetResponse)
def reset_demo(
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> DemoResetResponse:
    return reset_demo_dataset(
        db, org_id=ctx.org.id, user_id=ctx.user.id, ip_address=_client_ip(request)
    )
