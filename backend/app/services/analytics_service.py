from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CostRecord, Project, Team
from app.schemas.analytics import (
    AllocationItem,
    AnalyticsAllocationResponse,
    AnalyticsBreakdownResponse,
    AnalyticsMoversResponse,
    AnalyticsTimeseriesPoint,
    AnalyticsTimeseriesResponse,
    BreakdownDimLiteral,
    CostLedgerPageResponse,
    CostLedgerRow,
    MoverItem,
    MultiCloudCategoryRow,
    MultiCloudComparisonResponse,
    SortFieldLiteral,
)
from app.schemas.billing import BreakdownItem, DatasetScopeLiteral, GranularityLiteral


def _window(db: Session, org_id: UUID, is_demo: bool, days: int) -> tuple[date, date]:
    latest = db.scalar(
        select(func.max(CostRecord.usage_date)).where(
            CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
        )
    )
    end = latest or date.today()
    start = end - timedelta(days=days - 1)
    return start, end


def get_analytics_timeseries(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    days: int = 30,
    granularity: GranularityLiteral = "daily",
    provider: str | None = None,
    service: str | None = None,
    region: str | None = None,
) -> AnalyticsTimeseriesResponse:
    is_demo = dataset_scope == "demo"
    start, end = _window(db, org_id, is_demo, days)

    stmt = select(CostRecord.usage_date, func.sum(CostRecord.billed_cost)).where(
        CostRecord.org_id == org_id,
        CostRecord.is_demo.is_(is_demo),
        CostRecord.usage_date >= start,
        CostRecord.usage_date <= end,
    )
    if provider:
        stmt = stmt.where(CostRecord.provider == provider.lower())
    if service:
        stmt = stmt.where(CostRecord.service_name == service)
    if region:
        stmt = stmt.where(CostRecord.region == region)

    rows = db.execute(stmt.group_by(CostRecord.usage_date).order_by(CostRecord.usage_date)).all()
    buckets: dict[str, float] = defaultdict(float)
    total = 0.0
    for d, val in rows:
        amount = float(val or 0)
        total += amount
        if granularity == "weekly":
            iso = d.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        elif granularity == "monthly":
            key = d.strftime("%Y-%m")
        else:
            key = d.isoformat()
        buckets[key] += amount

    points = [
        AnalyticsTimeseriesPoint(period=k, cost=round(buckets[k], 2))
        for k in sorted(buckets)
    ]
    return AnalyticsTimeseriesResponse(
        dataset_scope=dataset_scope,
        granularity=granularity,
        points=points,
        total_spend=round(total, 2),
    )


def get_analytics_breakdown(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    dimension: BreakdownDimLiteral = "service",
    days: int = 30,
    provider: str | None = None,
) -> AnalyticsBreakdownResponse:
    is_demo = dataset_scope == "demo"
    start, end = _window(db, org_id, is_demo, days)

    if dimension == "team":
        col = func.coalesce(Team.name, "Unallocated")
        stmt = (
            select(col, func.sum(CostRecord.billed_cost))
            .outerjoin(Team, Team.id == CostRecord.team_id)
        )
    elif dimension == "project":
        col = func.coalesce(Project.name, "Unallocated")
        stmt = (
            select(col, func.sum(CostRecord.billed_cost))
            .outerjoin(Project, Project.id == CostRecord.project_id)
        )
    else:
        col_map = {
            "provider": CostRecord.provider,
            "service": CostRecord.service_name,
            "region": CostRecord.region,
            "category": CostRecord.service_category,
        }
        col = col_map[dimension]
        stmt = select(col, func.sum(CostRecord.billed_cost))

    stmt = stmt.where(
        CostRecord.org_id == org_id,
        CostRecord.is_demo.is_(is_demo),
        CostRecord.usage_date >= start,
        CostRecord.usage_date <= end,
    )
    if provider:
        stmt = stmt.where(CostRecord.provider == provider.lower())

    rows = db.execute(
        stmt.group_by(col).order_by(func.sum(CostRecord.billed_cost).desc())
    ).all()
    total = sum(float(v or 0) for _, v in rows)

    items = [
        BreakdownItem(
            name=str(name),
            cost=round(float(val or 0), 2),
            share_pct=round((float(val or 0) / total) * 100.0, 1) if total > 0 else 0.0,
        )
        for name, val in rows
    ]
    return AnalyticsBreakdownResponse(
        dataset_scope=dataset_scope,
        dimension=dimension,
        period_start=start,
        period_end=end,
        total_spend=round(total, 2),
        items=items,
    )


def get_analytics_movers(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    days: int = 30,
) -> AnalyticsMoversResponse:
    is_demo = dataset_scope == "demo"
    cur_start, cur_end = _window(db, org_id, is_demo, days)
    prev_end = cur_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days - 1)

    cur_rows = db.execute(
        select(CostRecord.service_name, func.sum(CostRecord.billed_cost))
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= cur_start,
            CostRecord.usage_date <= cur_end,
        )
        .group_by(CostRecord.service_name)
    ).all()
    prev_rows = db.execute(
        select(CostRecord.service_name, func.sum(CostRecord.billed_cost))
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= prev_start,
            CostRecord.usage_date <= prev_end,
        )
        .group_by(CostRecord.service_name)
    ).all()

    cur_map = {str(k): float(v or 0) for k, v in cur_rows}
    prev_map = {str(k): float(v or 0) for k, v in prev_rows}

    movers: list[MoverItem] = []
    for svc in set(cur_map) | set(prev_map):
        c = cur_map.get(svc, 0.0)
        p = prev_map.get(svc, 0.0)
        delta = c - p
        pct = round((delta / p) * 100.0, 1) if p > 0 else None
        movers.append(
            MoverItem(
                name=svc,
                current_spend=round(c, 2),
                prior_spend=round(p, 2),
                delta_amount=round(delta, 2),
                delta_pct=pct,
            )
        )

    risers = sorted([m for m in movers if m.delta_amount > 0], key=lambda x: -x.delta_amount)[:5]
    fallers = sorted([m for m in movers if m.delta_amount < 0], key=lambda x: x.delta_amount)[:5]

    return AnalyticsMoversResponse(
        dataset_scope=dataset_scope,
        period_start=cur_start,
        period_end=cur_end,
        risers=risers,
        fallers=fallers,
    )


def get_analytics_allocation(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    days: int = 30,
) -> AnalyticsAllocationResponse:
    team_brk = get_analytics_breakdown(db, org_id, dataset_scope, dimension="team", days=days)
    proj_brk = get_analytics_breakdown(db, org_id, dataset_scope, dimension="project", days=days)

    unalloc_team = sum(i.cost for i in team_brk.items if i.name == "Unallocated")
    total = team_brk.total_spend

    def _to_alloc(items: list[BreakdownItem]) -> list[AllocationItem]:
        return [
            AllocationItem(
                name=i.name,
                cost=i.cost,
                share_pct=i.share_pct,
                is_unallocated=(i.name == "Unallocated"),
            )
            for i in items
        ]

    return AnalyticsAllocationResponse(
        dataset_scope=dataset_scope,
        total_spend=total,
        unallocated_spend=round(unalloc_team, 2),
        unallocated_pct=round((unalloc_team / total) * 100.0, 1) if total > 0 else 0.0,
        by_team=_to_alloc(team_brk.items),
        by_project=_to_alloc(proj_brk.items),
    )


def get_multi_cloud_comparison(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    days: int = 30,
) -> MultiCloudComparisonResponse:
    is_demo = dataset_scope == "demo"
    start, end = _window(db, org_id, is_demo, days)

    rows = db.execute(
        select(
            CostRecord.service_category,
            CostRecord.provider,
            func.sum(CostRecord.billed_cost),
        )
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= start,
            CostRecord.usage_date <= end,
        )
        .group_by(CostRecord.service_category, CostRecord.provider)
    ).all()

    matrix: dict[str, dict[str, float]] = defaultdict(
        lambda: {"aws": 0.0, "azure": 0.0, "gcp": 0.0}
    )
    totals = {"aws": 0.0, "azure": 0.0, "gcp": 0.0}

    for cat, prov, val in rows:
        amount = float(val or 0)
        p = str(prov).lower()
        if p in totals:
            matrix[str(cat)][p] += amount
            totals[p] += amount

    categories = [
        MultiCloudCategoryRow(
            category=cat,
            aws=round(vals["aws"], 2),
            azure=round(vals["azure"], 2),
            gcp=round(vals["gcp"], 2),
            total=round(vals["aws"] + vals["azure"] + vals["gcp"], 2),
        )
        for cat, vals in sorted(
            matrix.items(),
            key=lambda kv: -(kv[1]["aws"] + kv[1]["azure"] + kv[1]["gcp"]),
        )
    ]

    return MultiCloudComparisonResponse(
        dataset_scope=dataset_scope,
        provider_totals={k: round(v, 2) for k, v in totals.items()},
        categories=categories,
    )


def get_cost_ledger_page(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    days: int = 30,
    provider: str | None = None,
    service: str | None = None,
    sort_by: SortFieldLiteral = "usage_date",
    sort_dir: str = "desc",
    limit: int = 25,
    offset: int = 0,
) -> CostLedgerPageResponse:
    is_demo = dataset_scope == "demo"
    start, end = _window(db, org_id, is_demo, days)

    filters = [
        CostRecord.org_id == org_id,
        CostRecord.is_demo.is_(is_demo),
        CostRecord.usage_date >= start,
        CostRecord.usage_date <= end,
    ]
    if provider:
        filters.append(CostRecord.provider == provider.lower())
    if service:
        filters.append(CostRecord.service_name.ilike(f"%{service.strip()}%"))

    total_rows = int(db.scalar(select(func.count(CostRecord.id)).where(*filters)) or 0)

    sort_col_map = {
        "usage_date": CostRecord.usage_date,
        "billed_cost": CostRecord.billed_cost,
        "provider": CostRecord.provider,
        "service_name": CostRecord.service_name,
    }
    sort_col = sort_col_map[sort_by]
    order_expr = sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc()

    rows = db.execute(
        select(CostRecord, Team.name, Project.name)
        .outerjoin(Team, Team.id == CostRecord.team_id)
        .outerjoin(Project, Project.id == CostRecord.project_id)
        .where(*filters)
        .order_by(order_expr, CostRecord.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        CostLedgerRow(
            id=rec.id,
            usage_date=rec.usage_date,
            provider=rec.provider,
            service_name=rec.service_name,
            service_category=rec.service_category,
            region=rec.region,
            resource_id=rec.resource_id,
            billed_cost=round(float(rec.billed_cost), 4),
            effective_cost=round(float(rec.effective_cost), 4),
            currency=rec.currency,
            team_name=team_name,
            project_name=project_name,
            data_source=rec.data_source,
        )
        for rec, team_name, project_name in rows
    ]

    return CostLedgerPageResponse(
        dataset_scope=dataset_scope,
        total_rows=total_rows,
        limit=limit,
        offset=offset,
        items=items,
    )
