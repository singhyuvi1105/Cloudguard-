from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models import Budget, Notification, Report
from app.schemas.billing import DatasetScopeLiteral
from app.schemas.governance import (
    BudgetAlertResponse,
    BudgetCreateRequest,
    BudgetEvaluateResponse,
    BudgetResponse,
    NotificationResponse,
    ReportCreateRequest,
    ReportResponse,
)
from app.services.budget_service import (
    evaluate_budgets,
    list_budget_alerts,
    list_budgets_with_spend,
)
from app.services.report_service import generate_report

router = APIRouter(tags=["Budgets, Notifications & Reports"])


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------
@router.get("/budgets", response_model=list[BudgetResponse])
def get_budgets(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[BudgetResponse]:
    return list_budgets_with_spend(db, ctx.org.id, dataset_scope)


@router.post("/budgets", response_model=BudgetResponse, status_code=201)
def create_budget(
    payload: BudgetCreateRequest,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> BudgetResponse:
    b = Budget(
        org_id=ctx.org.id,
        name=payload.name.strip(),
        scope_type=payload.scope_type,
        scope_value=payload.scope_value,
        monthly_limit=Decimal(f"{payload.monthly_limit:.6f}"),
        currency=payload.currency.upper(),
        thresholds_pct=sorted({int(x) for x in payload.thresholds_pct if 1 <= x <= 200}),
        forecast_alert_enabled=payload.forecast_alert_enabled,
        is_demo=(payload.dataset_scope == "demo"),
        created_by=ctx.user.id,
    )
    db.add(b)
    db.commit()
    evaluate_budgets(db, ctx.org.id, payload.dataset_scope)
    items = list_budgets_with_spend(db, ctx.org.id, payload.dataset_scope)
    return next(i for i in items if i.id == b.id)


@router.post("/budgets/evaluate", response_model=BudgetEvaluateResponse)
def run_budget_evaluation(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> BudgetEvaluateResponse:
    return evaluate_budgets(db, ctx.org.id, dataset_scope)


@router.delete("/budgets/{budget_id}")
def delete_budget(
    budget_id: UUID,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    b = db.scalar(select(Budget).where(Budget.id == budget_id, Budget.org_id == ctx.org.id))
    if b is None:
        raise NotFoundError("Budget not found.")
    db.delete(b)
    db.commit()
    return {"status": "deleted"}


@router.get("/budgets/{budget_id}/alerts", response_model=list[BudgetAlertResponse])
def get_budget_alerts(
    budget_id: UUID,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[BudgetAlertResponse]:
    b = db.scalar(select(Budget).where(Budget.id == budget_id, Budget.org_id == ctx.org.id))
    if b is None:
        raise NotFoundError("Budget not found.")
    return list_budget_alerts(db, ctx.org.id, budget_id)


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    unread_only: bool = Query(default=False),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    stmt = select(Notification).where(Notification.org_id == ctx.org.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(100)).all()
    return [
        NotificationResponse(
            id=r.id,
            type=r.type,
            severity=r.severity,
            title=r.title,
            body=r.body,
            link_path=r.link_path,
            is_read=r.is_read,
            read_at=r.read_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/notifications/{notif_id}/read", response_model=NotificationResponse)
def mark_read(
    notif_id: UUID,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    row = db.scalar(
        select(Notification).where(
            Notification.id == notif_id, Notification.org_id == ctx.org.id
        )
    )
    if row is None:
        raise NotFoundError("Notification not found.")
    row.is_read = True
    row.read_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return NotificationResponse(
        id=row.id,
        type=row.type,
        severity=row.severity,
        title=row.title,
        body=row.body,
        link_path=row.link_path,
        is_read=row.is_read,
        read_at=row.read_at,
        created_at=row.created_at,
    )


@router.post("/notifications/read-all")
def mark_all_read(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    res = db.execute(
        update(Notification)
        .where(Notification.org_id == ctx.org.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(UTC))
    )
    db.commit()
    return {"marked_read": int(res.rowcount or 0)}


# ---------------------------------------------------------------------------
# Reports & Exports
# ---------------------------------------------------------------------------
@router.get("/reports", response_model=list[ReportResponse])
def list_reports(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    rows = db.scalars(
        select(Report)
        .where(Report.org_id == ctx.org.id)
        .order_by(Report.created_at.desc())
        .limit(50)
    ).all()
    return [
        ReportResponse(
            id=r.id,
            report_type=r.report_type,
            format=r.format,
            period_start=r.period_start,
            period_end=r.period_end,
            dataset_scope=r.dataset_scope,
            file_size_bytes=r.file_size_bytes,
            status=r.status,
            created_at=r.created_at,
            completed_at=r.completed_at,
        )
        for r in rows
    ]


@router.post("/reports", response_model=ReportResponse, status_code=201)
def create_report(
    payload: ReportCreateRequest,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> ReportResponse:
    rep = generate_report(
        db,
        org_id=ctx.org.id,
        org_name=ctx.org.name,
        user_id=ctx.user.id,
        payload=payload,
    )
    return ReportResponse(
        id=rep.id,
        report_type=rep.report_type,
        format=rep.format,
        period_start=rep.period_start,
        period_end=rep.period_end,
        dataset_scope=rep.dataset_scope,
        file_size_bytes=rep.file_size_bytes,
        status=rep.status,
        created_at=rep.created_at,
        completed_at=rep.completed_at,
    )


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: UUID,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> Response:
    rep = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == ctx.org.id))
    if rep is None or not rep.storage_key:
        raise NotFoundError("Report not found.")
    path = Path(rep.storage_key)
    if not path.exists():
        raise NotFoundError("Report artifact is missing.")
    media = "application/pdf" if rep.format == "pdf" else "text/csv; charset=utf-8"
    fname = f"cloudguard-{rep.report_type}-{rep.period_end}.{rep.format}"
    return Response(
        content=path.read_bytes(),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.delete("/reports/{report_id}")
def delete_report(
    report_id: UUID,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    rep = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == ctx.org.id))
    if rep is None:
        raise NotFoundError("Report not found.")
    if rep.storage_key:
        p = Path(rep.storage_key)
        if p.exists():
            p.unlink()
    db.delete(rep)
    db.commit()
    return {"status": "deleted"}
