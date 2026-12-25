from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models import Anomaly
from app.schemas.anomaly import (
    AnomalyDetectRequest,
    AnomalyDetectResponse,
    AnomalyResponse,
    AnomalyStatusLiteral,
    AnomalyUpdateRequest,
    SeverityLiteral,
)
from app.schemas.billing import DatasetScopeLiteral
from app.services.anomaly_service import (
    _to_response,
    list_anomalies,
    run_anomaly_detection,
    update_anomaly_status,
)

router = APIRouter(prefix="/anomalies", tags=["AI Anomaly Detection"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=list[AnomalyResponse])
def get_anomalies(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    severity: SeverityLiteral | None = Query(default=None),
    status: AnomalyStatusLiteral | None = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[AnomalyResponse]:
    return list_anomalies(
        db, ctx.org.id, dataset_scope, severity=severity, status=status
    )


@router.get("/{anomaly_id}", response_model=AnomalyResponse)
def get_anomaly(
    anomaly_id: UUID,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> AnomalyResponse:
    row = db.scalar(
        select(Anomaly).where(Anomaly.id == anomaly_id, Anomaly.org_id == ctx.org.id)
    )
    if row is None:
        raise NotFoundError("Anomaly not found.")
    return _to_response(row)


@router.post("/detect", response_model=AnomalyDetectResponse, status_code=201)
def detect(
    payload: AnomalyDetectRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> AnomalyDetectResponse:
    return run_anomaly_detection(
        db,
        org=ctx.org,
        user_id=ctx.user.id,
        dataset_scope=payload.dataset_scope,
        min_impact_override=payload.min_impact_usd,
        ip_address=_client_ip(request),
    )


@router.patch("/{anomaly_id}", response_model=AnomalyResponse)
def patch_anomaly(
    anomaly_id: UUID,
    payload: AnomalyUpdateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> AnomalyResponse:
    return update_anomaly_status(
        db,
        org_id=ctx.org.id,
        user_id=ctx.user.id,
        anomaly_id=anomaly_id,
        payload=payload,
        ip_address=_client_ip(request),
    )
