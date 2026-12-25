from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Budget, BudgetAlert, CostRecord, Notification
from app.schemas.billing import DatasetScopeLiteral
from app.schemas.governance import (
    BudgetAlertResponse,
    BudgetEvaluateResponse,
    BudgetResponse,
)


def _billing_month_window(db: Session, org_id: UUID, is_demo: bool) -> tuple[date, date]:
    latest = db.scalar(
        select(func.max(CostRecord.usage_date)).where(
            CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
        )
    )
    end_d = latest or date.today()
    month_start = end_d.replace(day=1)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    month_end = next_month - timedelta(days=1)
    return month_start, month_end


def _budget_spend(db: Session, budget: Budget, month_start: date, month_end: date) -> float:
    stmt = select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
        CostRecord.org_id == budget.org_id,
        CostRecord.is_demo.is_(budget.is_demo),
        CostRecord.usage_date >= month_start,
        CostRecord.usage_date <= month_end,
    )
    if budget.scope_type == "provider" and budget.scope_value:
        stmt = stmt.where(CostRecord.provider == budget.scope_value.lower())
    elif budget.scope_type == "service" and budget.scope_value:
        stmt = stmt.where(CostRecord.service_name == budget.scope_value)
    return float(db.scalar(stmt) or 0)


def list_budgets_with_spend(
    db: Session, org_id: UUID, dataset_scope: DatasetScopeLiteral
) -> list[BudgetResponse]:
    is_demo = dataset_scope == "demo"
    m_start, m_end = _billing_month_window(db, org_id, is_demo)
    rows = db.scalars(
        select(Budget)
        .where(Budget.org_id == org_id, Budget.is_demo.is_(is_demo))
        .order_by(Budget.created_at.desc())
    ).all()
    out: list[BudgetResponse] = []
    for b in rows:
        spend = _budget_spend(db, b, m_start, m_end)
        limit = float(b.monthly_limit)
        util = round((spend / limit) * 100.0, 1) if limit > 0 else 0.0
        out.append(
            BudgetResponse(
                id=b.id,
                name=b.name,
                scope_type=b.scope_type,
                scope_value=b.scope_value,
                monthly_limit=round(limit, 2),
                currency=b.currency,
                thresholds_pct=sorted({int(x) for x in (b.thresholds_pct or [50, 75, 90, 100])}),
                current_spend=round(spend, 2),
                utilization_pct=util,
                is_active=b.is_active,
                is_demo=b.is_demo,
                created_at=b.created_at,
            )
        )
    return out


def evaluate_budgets(
    db: Session, org_id: UUID, dataset_scope: DatasetScopeLiteral
) -> BudgetEvaluateResponse:
    is_demo = dataset_scope == "demo"
    m_start, m_end = _billing_month_window(db, org_id, is_demo)
    budgets = db.scalars(
        select(Budget).where(
            Budget.org_id == org_id,
            Budget.is_demo.is_(is_demo),
            Budget.is_active.is_(True),
        )
    ).all()

    new_alerts = 0
    new_notifs = 0
    for b in budgets:
        spend = _budget_spend(db, b, m_start, m_end)
        limit = float(b.monthly_limit)
        util = (spend / limit) * 100.0 if limit > 0 else 0.0
        thresholds = sorted({int(x) for x in (b.thresholds_pct or [50, 75, 90, 100])})

        for pct in thresholds:
            if util < pct:
                continue
            exists = db.scalar(
                select(BudgetAlert.id).where(
                    BudgetAlert.budget_id == b.id,
                    BudgetAlert.billing_month == m_start,
                    BudgetAlert.threshold_pct == pct,
                    BudgetAlert.alert_type == "threshold",
                )
            )
            if exists is not None:
                continue
            db.add(
                BudgetAlert(
                    org_id=org_id,
                    budget_id=b.id,
                    billing_month=m_start,
                    threshold_pct=pct,
                    alert_type="threshold",
                    actual_spend=Decimal(f"{spend:.6f}"),
                    utilization_pct=Decimal(f"{util:.2f}"),
                )
            )
            sev = (
                "critical"
                if pct >= 100
                else "high"
                if pct >= 90
                else "warning"
                if pct >= 75
                else "info"
            )
            db.add(
                Notification(
                    org_id=org_id,
                    user_id=None,
                    type="budget_alert",
                    severity=sev,
                    title=f"Budget '{b.name}' reached {pct}% threshold",
                    body=(
                        f"Spend is ${spend:,.2f} of ${limit:,.2f} monthly limit "
                        f"({util:.1f}% utilized for {m_start.strftime('%Y-%m')})."
                    ),
                    link_path="/budgets",
                )
            )
            new_alerts += 1
            new_notifs += 1

    db.commit()
    return BudgetEvaluateResponse(
        budgets_evaluated=len(budgets),
        new_alerts_triggered=new_alerts,
        notifications_created=new_notifs,
    )


def list_budget_alerts(db: Session, org_id: UUID, budget_id: UUID) -> list[BudgetAlertResponse]:
    rows = db.scalars(
        select(BudgetAlert)
        .where(BudgetAlert.org_id == org_id, BudgetAlert.budget_id == budget_id)
        .order_by(BudgetAlert.triggered_at.desc())
    ).all()
    return [
        BudgetAlertResponse(
            id=r.id,
            budget_id=r.budget_id,
            billing_month=r.billing_month,
            threshold_pct=r.threshold_pct,
            alert_type=r.alert_type,
            actual_spend=round(float(r.actual_spend), 2),
            utilization_pct=round(float(r.utilization_pct), 1),
            triggered_at=r.triggered_at,
        )
        for r in rows
    ]
