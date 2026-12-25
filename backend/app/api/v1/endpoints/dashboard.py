from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context
from app.core.database import get_db
from app.schemas.billing import (
    DashboardBreakdownResponse,
    DashboardSummaryResponse,
    DatasetScopeLiteral,
    GranularityLiteral,
    SpendTrendResponse,
)
from app.services.dashboard_service import (
    get_dashboard_breakdown,
    get_dashboard_summary,
    get_spend_trend,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def summary(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    return get_dashboard_summary(db, ctx.org.id, dataset_scope, days=days)


@router.get("/spend-trend", response_model=SpendTrendResponse)
def spend_trend(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    granularity: GranularityLiteral = Query(default="daily"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SpendTrendResponse:
    return get_spend_trend(
        db, ctx.org.id, dataset_scope, days=days, granularity=granularity
    )


@router.get("/breakdown", response_model=DashboardBreakdownResponse)
def breakdown(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    top_n: int = Query(default=8, ge=1, le=20),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> DashboardBreakdownResponse:
    return get_dashboard_breakdown(db, ctx.org.id, dataset_scope, days=days, top_n=top_n)
