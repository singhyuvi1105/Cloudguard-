from __future__ import annotations

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import CostRecord, SimulationScenario
from app.schemas.forecast import SimulationResponse, SimulationRunRequest


def run_what_if_simulation(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    payload: SimulationRunRequest,
) -> SimulationResponse:
    """Deterministic cost delta simulation against actual trailing category spend."""
    is_demo = payload.dataset_scope == "demo"
    latest = db.scalar(
        select(func.max(CostRecord.usage_date)).where(
            CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
        )
    )
    end_d = latest or date.today()
    start_d = end_d - timedelta(days=payload.baseline_period_days - 1)

    cat_rows = db.execute(
        select(CostRecord.service_category, func.sum(CostRecord.billed_cost))
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= start_d,
            CostRecord.usage_date <= end_d,
        )
        .group_by(CostRecord.service_category)
    ).all()

    scale_to_month = 30.0 / max(payload.baseline_period_days, 1)
    by_cat = {str(k): float(v or 0) * scale_to_month for k, v in cat_rows}
    baseline_monthly = sum(by_cat.values())
    compute_monthly = by_cat.get("compute", 0.0)
    storage_monthly = by_cat.get("storage", 0.0)

    growth_delta = baseline_monthly * (payload.monthly_growth_pct / 100.0)
    grown_compute = compute_monthly * (1.0 + payload.monthly_growth_pct / 100.0)
    grown_storage = storage_monthly * (1.0 + payload.monthly_growth_pct / 100.0)

    sp_savings = (
        grown_compute
        * (payload.savings_plan_shift_pct / 100.0)
        * (payload.savings_plan_discount_pct / 100.0)
    )
    rightsizing_savings = grown_compute * (payload.rightsizing_savings_pct / 100.0)
    # Conservative ~20% unit-cost reduction modeling gp2 -> gp3 / tiering shift
    storage_savings = grown_storage * (payload.storage_tier_shift_pct / 100.0) * 0.20

    projected = max(
        0.0,
        baseline_monthly + growth_delta - sp_savings - rightsizing_savings - storage_savings,
    )
    monthly_delta = projected - baseline_monthly

    breakdown = {
        "baseline_compute_monthly": round(compute_monthly, 2),
        "baseline_storage_monthly": round(storage_monthly, 2),
        "growth_impact_monthly": round(growth_delta, 2),
        "savings_plan_savings_monthly": round(sp_savings, 2),
        "rightsizing_savings_monthly": round(rightsizing_savings, 2),
        "storage_tier_savings_monthly": round(storage_savings, 2),
        "assumptions": [
            f"Savings Plan discount assumed at {payload.savings_plan_discount_pct:.1f}%",
            "Storage tiering assumes 20% effective unit-price reduction on shifted share",
        ],
    }

    saved_id: UUID | None = None
    saved_at = None
    if payload.save_scenario:
        row = SimulationScenario(
            org_id=org_id,
            created_by=user_id,
            name=payload.name.strip(),
            description=payload.description,
            dataset_scope=payload.dataset_scope,
            baseline_period_days=payload.baseline_period_days,
            parameters_json=payload.model_dump(exclude={"name", "description", "save_scenario"}),
            result_summary_json={
                "baseline_monthly_cost": round(baseline_monthly, 2),
                "projected_monthly_cost": round(projected, 2),
                "monthly_delta": round(monthly_delta, 2),
                "annualized_delta": round(monthly_delta * 12.0, 2),
                "breakdown": breakdown,
            },
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        saved_id = row.id
        saved_at = row.created_at

    return SimulationResponse(
        id=saved_id,
        name=payload.name.strip(),
        dataset_scope=payload.dataset_scope,
        baseline_monthly_cost=round(baseline_monthly, 2),
        projected_monthly_cost=round(projected, 2),
        monthly_delta=round(monthly_delta, 2),
        annualized_delta=round(monthly_delta * 12.0, 2),
        breakdown=breakdown,
        created_at=saved_at,
    )


def list_simulations(db: Session, org_id: UUID) -> list[SimulationResponse]:
    rows = db.scalars(
        select(SimulationScenario)
        .where(SimulationScenario.org_id == org_id)
        .order_by(SimulationScenario.created_at.desc())
        .limit(30)
    ).all()
    results: list[SimulationResponse] = []
    for r in rows:
        res = r.result_summary_json or {}
        results.append(
            SimulationResponse(
                id=r.id,
                name=r.name,
                dataset_scope=r.dataset_scope,
                baseline_monthly_cost=float(res.get("baseline_monthly_cost", 0)),
                projected_monthly_cost=float(res.get("projected_monthly_cost", 0)),
                monthly_delta=float(res.get("monthly_delta", 0)),
                annualized_delta=float(res.get("annualized_delta", 0)),
                breakdown=dict(res.get("breakdown", {})),
                created_at=r.created_at,
            )
        )
    return results


def delete_simulation(db: Session, org_id: UUID, scenario_id: UUID) -> None:
    row = db.scalar(
        select(SimulationScenario).where(
            SimulationScenario.id == scenario_id, SimulationScenario.org_id == org_id
        )
    )
    if row is None:
        raise NotFoundError("Simulation scenario not found.")
    db.delete(row)
    db.commit()
