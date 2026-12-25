from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context
from app.core.database import get_db
from app.schemas.analytics import (
    AnalyticsAllocationResponse,
    AnalyticsBreakdownResponse,
    AnalyticsMoversResponse,
    AnalyticsTimeseriesResponse,
    BreakdownDimLiteral,
    CostLedgerPageResponse,
    MultiCloudComparisonResponse,
    SortFieldLiteral,
)
from app.schemas.billing import DatasetScopeLiteral, GranularityLiteral
from app.services.analytics_service import (
    get_analytics_allocation,
    get_analytics_breakdown,
    get_analytics_movers,
    get_analytics_timeseries,
    get_cost_ledger_page,
    get_multi_cloud_comparison,
)

router = APIRouter(prefix="/analytics", tags=["Cost Analytics"])


@router.get("/timeseries", response_model=AnalyticsTimeseriesResponse)
def timeseries(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    granularity: GranularityLiteral = Query(default="daily"),
    provider: str | None = Query(default=None),
    service: str | None = Query(default=None),
    region: str | None = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> AnalyticsTimeseriesResponse:
    return get_analytics_timeseries(
        db,
        ctx.org.id,
        dataset_scope,
        days=days,
        granularity=granularity,
        provider=provider,
        service=service,
        region=region,
    )


@router.get("/breakdown", response_model=AnalyticsBreakdownResponse)
def breakdown(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    dimension: BreakdownDimLiteral = Query(default="service"),
    days: int = Query(default=30, ge=1, le=365),
    provider: str | None = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> AnalyticsBreakdownResponse:
    return get_analytics_breakdown(
        db, ctx.org.id, dataset_scope, dimension=dimension, days=days, provider=provider
    )


@router.get("/movers", response_model=AnalyticsMoversResponse)
def movers(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=180),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> AnalyticsMoversResponse:
    return get_analytics_movers(db, ctx.org.id, dataset_scope, days=days)


@router.get("/allocation", response_model=AnalyticsAllocationResponse)
def allocation(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> AnalyticsAllocationResponse:
    return get_analytics_allocation(db, ctx.org.id, dataset_scope, days=days)


@router.get("/multi-cloud", response_model=MultiCloudComparisonResponse)
def multi_cloud(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> MultiCloudComparisonResponse:
    return get_multi_cloud_comparison(db, ctx.org.id, dataset_scope, days=days)


@router.get("/records", response_model=CostLedgerPageResponse)
def records(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    days: int = Query(default=30, ge=1, le=365),
    provider: str | None = Query(default=None),
    service: str | None = Query(default=None),
    sort_by: SortFieldLiteral = Query(default="usage_date"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> CostLedgerPageResponse:
    return get_cost_ledger_page(
        db,
        ctx.org.id,
        dataset_scope,
        days=days,
        provider=provider,
        service=service,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
