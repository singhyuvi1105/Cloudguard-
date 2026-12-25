from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Anomaly, Budget, CostRecord, Recommendation
from app.schemas.billing import (
    BreakdownItem,
    DashboardBreakdownResponse,
    DashboardSummaryResponse,
    DatasetScopeLiteral,
    GranularityLiteral,
    SpendTrendPoint,
    SpendTrendResponse,
)


def _scope_window(db: Session, org_id: UUID, is_demo: bool, days: int) -> tuple[date, date]:
    latest = db.scalar(
        select(func.max(CostRecord.usage_date)).where(
            CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
        )
    )
    period_end = latest or date.today()
    period_start = period_end - timedelta(days=days - 1)
    return period_start, period_end


def get_dashboard_summary(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    days: int = 30,
) -> DashboardSummaryResponse:
    is_demo = dataset_scope == "demo"
    period_start, period_end = _scope_window(db, org_id, is_demo, days)
    prior_end = period_start - timedelta(days=1)
    prior_start = prior_end - timedelta(days=days - 1)
    month_start = period_end.replace(day=1)

    total_raw = db.scalar(
        select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= period_start,
            CostRecord.usage_date <= period_end,
        )
    )
    prior_raw = db.scalar(
        select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= prior_start,
            CostRecord.usage_date <= prior_end,
        )
    )
    mtd_raw = db.scalar(
        select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= month_start,
            CostRecord.usage_date <= period_end,
        )
    )
    record_count = int(
        db.scalar(
            select(func.count(CostRecord.id)).where(
                CostRecord.org_id == org_id,
                CostRecord.is_demo.is_(is_demo),
                CostRecord.usage_date >= period_start,
                CostRecord.usage_date <= period_end,
            )
        )
        or 0
    )
    provider_count = int(
        db.scalar(
            select(func.count(func.distinct(CostRecord.provider))).where(
                CostRecord.org_id == org_id,
                CostRecord.is_demo.is_(is_demo),
            )
        )
        or 0
    )

    total_spend = float(total_raw or 0)
    prior_spend = float(prior_raw or 0)
    mtd_spend = float(mtd_raw or 0)
    delta_pct = (
        round(((total_spend - prior_spend) / prior_spend) * 100.0, 2)
        if prior_spend > 0
        else None
    )

    active_anomalies = int(
        db.scalar(
            select(func.count(Anomaly.id)).where(
                Anomaly.org_id == org_id,
                Anomaly.is_demo.is_(is_demo),
                Anomaly.status == "open",
            )
        )
        or 0
    )

    rec_count = int(
        db.scalar(
            select(func.count(Recommendation.id)).where(
                Recommendation.org_id == org_id,
                Recommendation.is_demo.is_(is_demo),
                Recommendation.status.in_(("open", "in_review")),
            )
        )
        or 0
    )
    est_savings: float | None = None
    if rec_count > 0:
        savings_raw = db.scalar(
            select(func.coalesce(func.sum(Recommendation.estimated_monthly_savings), 0)).where(
                Recommendation.org_id == org_id,
                Recommendation.is_demo.is_(is_demo),
                Recommendation.status.in_(("open", "in_review")),
            )
        )
        est_savings = round(float(savings_raw or 0), 2)

    org_budget_limit = db.scalar(
        select(func.sum(Budget.monthly_limit)).where(
            Budget.org_id == org_id,
            Budget.is_demo.is_(is_demo),
            Budget.is_active.is_(True),
            Budget.scope_type == "org",
        )
    )
    budget_util: float | None = None
    if org_budget_limit and float(org_budget_limit) > 0:
        budget_util = round((mtd_spend / float(org_budget_limit)) * 100.0, 1)

    return DashboardSummaryResponse(
        dataset_scope=dataset_scope,
        period_start=period_start,
        period_end=period_end,
        total_spend=round(total_spend, 2),
        prior_period_spend=round(prior_spend, 2),
        delta_pct=delta_pct,
        daily_avg=round(total_spend / max(days, 1), 2),
        mtd_spend=round(mtd_spend, 2),
        active_anomalies=active_anomalies,
        estimated_monthly_savings=est_savings,
        budget_utilization_pct=budget_util,
        record_count=record_count,
        provider_count=provider_count,
        has_data=record_count > 0,
    )


def get_spend_trend(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    days: int = 30,
    granularity: GranularityLiteral = "daily",
) -> SpendTrendResponse:
    is_demo = dataset_scope == "demo"
    period_start, period_end = _scope_window(db, org_id, is_demo, days)
    rows = db.execute(
        select(CostRecord.usage_date, func.sum(CostRecord.billed_cost))
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= period_start,
            CostRecord.usage_date <= period_end,
        )
        .group_by(CostRecord.usage_date)
        .order_by(CostRecord.usage_date.asc())
    ).all()

    buckets: dict[str, float] = defaultdict(float)
    for usage_date, total in rows:
        if granularity == "weekly":
            iso = usage_date.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        elif granularity == "monthly":
            key = usage_date.strftime("%Y-%m")
        else:
            key = usage_date.isoformat()
        buckets[key] += float(total or 0)

    points = [
        SpendTrendPoint(period=k, cost=round(buckets[k], 2)) for k in sorted(buckets.keys())
    ]
    return SpendTrendResponse(dataset_scope=dataset_scope, granularity=granularity, points=points)


def get_dashboard_breakdown(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    days: int = 30,
    top_n: int = 8,
) -> DashboardBreakdownResponse:
    is_demo = dataset_scope == "demo"
    period_start, period_end = _scope_window(db, org_id, is_demo, days)

    prov_rows = db.execute(
        select(CostRecord.provider, func.sum(CostRecord.billed_cost))
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= period_start,
            CostRecord.usage_date <= period_end,
        )
        .group_by(CostRecord.provider)
        .order_by(func.sum(CostRecord.billed_cost).desc())
    ).all()

    svc_rows = db.execute(
        select(CostRecord.service_name, func.sum(CostRecord.billed_cost))
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= period_start,
            CostRecord.usage_date <= period_end,
        )
        .group_by(CostRecord.service_name)
        .order_by(func.sum(CostRecord.billed_cost).desc())
        .limit(top_n)
    ).all()

    total_spend = sum(float(v or 0) for _, v in prov_rows)

    def _items(rows: list[tuple[str, object]]) -> list[BreakdownItem]:
        return [
            BreakdownItem(
                name=str(name),
                cost=round(float(val or 0), 2),
                share_pct=round((float(val or 0) / total_spend) * 100.0, 1)
                if total_spend > 0
                else 0.0,
            )
            for name, val in rows
        ]

    return DashboardBreakdownResponse(
        dataset_scope=dataset_scope,
        total_spend=round(total_spend, 2),
        by_provider=_items(prov_rows),
        by_service=_items(svc_rows),
    )
