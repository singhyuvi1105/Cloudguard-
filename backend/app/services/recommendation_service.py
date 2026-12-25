from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import (
    CostRecord,
    Recommendation,
    ResourceInventory,
    ResourceMetric,
    SavingsLedger,
)
from app.schemas.billing import DatasetScopeLiteral
from app.schemas.recommendation import (
    EvidenceLevelLiteral,
    OptimizeAnalyzeResponse,
    RecommendationResponse,
    RecommendationUpdateRequest,
    RecStatusLiteral,
    SavingsSummaryResponse,
)
from app.services.audit_service import record_audit_event

# Approximate AWS On-Demand monthly prices (us-east-1, 730 hrs/mo) for transparent estimates
EBS_PRICE_PER_GB_MONTH = {"gp2": 0.10, "gp3": 0.08, "io1": 0.125}
INSTANCE_RIGHTSIZE_MAP: dict[str, tuple[str, float, float]] = {
    "m6i.xlarge": ("m6i.large", 140.16, 70.08),
    "c6i.2xlarge": ("c6i.xlarge", 248.20, 124.10),
    "m5.large": ("m5.medium", 70.08, 35.04),
    "m5.xlarge": ("m5.large", 140.16, 70.08),
    "r6g.xlarge": ("r6g.large", 183.96, 91.98),
}


def _fingerprint(org_id: UUID, key: str) -> str:
    return hashlib.sha256(f"{org_id}|rec|{key}".encode()).hexdigest()


def _to_dto(row: Recommendation) -> RecommendationResponse:
    return RecommendationResponse(
        id=row.id,
        category=row.category,
        provider=row.provider,
        service_name=row.service_name,
        region=row.region,
        resource_id=row.resource_id,
        title=row.title,
        summary=row.summary,
        evidence_level=row.evidence_level,  # type: ignore[arg-type]
        estimated_monthly_savings=round(float(row.estimated_monthly_savings), 2),
        confidence_score=round(float(row.confidence_score), 2),
        explanation_json=row.explanation_json,
        manual_steps_json=list(row.manual_steps_json or []),
        status=row.status,  # type: ignore[arg-type]
        is_read_only=True,
        is_demo=row.is_demo,
        created_at=row.created_at,
    )


def analyze_recommendations(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    ip_address: str | None = None,
) -> OptimizeAnalyzeResponse:
    is_demo = dataset_scope == "demo"
    now = datetime.now(UTC)

    existing_fps = set(
        db.scalars(
            select(Recommendation.fingerprint).where(
                Recommendation.org_id == org_id, Recommendation.is_demo.is_(is_demo)
            )
        ).all()
    )

    candidates: list[Recommendation] = []

    def _add(
        *,
        fp_key: str,
        category: str,
        provider: str,
        service_name: str,
        region: str,
        resource_id: str | None,
        resource_inventory_id: UUID | None,
        cloud_account_id: UUID | None,
        title: str,
        summary: str,
        evidence_level: EvidenceLevelLiteral,
        est_savings: float,
        confidence: float,
        explanation: dict[str, object],
        manual_steps: list[str],
    ) -> None:
        fp = _fingerprint(org_id, fp_key)
        candidates.append(
            Recommendation(
                org_id=org_id,
                cloud_account_id=cloud_account_id,
                resource_inventory_id=resource_inventory_id,
                category=category,
                provider=provider,
                service_name=service_name,
                region=region,
                resource_id=resource_id,
                title=title,
                summary=summary,
                evidence_level=evidence_level,
                estimated_monthly_savings=Decimal(f"{max(0.0, est_savings):.6f}"),
                confidence_score=Decimal(f"{confidence:.2f}"),
                explanation_json=explanation,
                manual_steps_json=manual_steps,
                status="open",
                fingerprint=fp,
                is_demo=is_demo,
            )
        )

    # 1. Metric-verified: Unattached EBS volumes (>= 7 days detached)
    volumes = db.scalars(
        select(ResourceInventory).where(
            ResourceInventory.org_id == org_id,
            ResourceInventory.is_demo.is_(is_demo),
            ResourceInventory.resource_type == "ebs_volume",
            ResourceInventory.state == "available",
        )
    ).all()
    for vol in volumes:
        if vol.detached_since is None:
            continue
        detached_dt = (
            vol.detached_since
            if vol.detached_since.tzinfo is not None
            else vol.detached_since.replace(tzinfo=UTC)
        )
        detached_days = (now - detached_dt).days
        if detached_days < 7 or not vol.size_gb:
            continue
        vtype = str((vol.metadata_json or {}).get("volume_type", "gp2")).lower()
        rate = EBS_PRICE_PER_GB_MONTH.get(vtype, 0.10)
        savings = vol.size_gb * rate
        _add(
            fp_key=f"ebs_orphan|{vol.resource_id}",
            category="unattached_storage",
            provider=vol.provider,
            service_name="Amazon EBS",
            region=vol.region,
            resource_id=vol.resource_id,
            resource_inventory_id=vol.id,
            cloud_account_id=vol.cloud_account_id,
            title=f"Unattached EBS volume {vol.resource_id} ({vol.size_gb} GB {vtype})",
            summary=(
                f"Volume '{vol.resource_name or vol.resource_id}' has been in 'available' "
                f"(unattached) state for {detached_days} days. Snapshot and delete manually "
                "if no longer needed."
            ),
            evidence_level="metric_verified",
            est_savings=savings,
            confidence=0.92,
            explanation={
                "formula": f"{vol.size_gb} GB * ${rate:.3f}/GB-mo = ${savings:.2f}/mo",
                "detached_days": detached_days,
                "volume_type": vtype,
                "assumptions": ["Based on standard AWS EBS list price; snapshots cost ~$0.05/GB"],
                "limitations": ["Does not execute deletion — confirm with volume owner first."],
            },
            manual_steps=[
                "Confirm with application owner that the volume is not reserved for DR.",
                f"Create a final snapshot: aws ec2 create-snapshot --volume-id {vol.resource_id}",
                "Delete manually after snapshot completes (read-only advisor does not execute).",
            ],
        )

    # 2. Metric-verified: Underutilized EC2 instances (>= 14d CloudWatch telemetry)
    instances = db.scalars(
        select(ResourceInventory).where(
            ResourceInventory.org_id == org_id,
            ResourceInventory.is_demo.is_(is_demo),
            ResourceInventory.resource_type == "ec2_instance",
            ResourceInventory.state == "running",
        )
    ).all()
    has_any_compute_metrics = False
    for inst in instances:
        m_rows = db.scalars(
            select(ResourceMetric).where(
                ResourceMetric.org_id == org_id,
                ResourceMetric.resource_inventory_id == inst.id,
                ResourceMetric.is_demo.is_(is_demo),
            )
        ).all()
        if len(m_rows) < 14:
            continue
        has_any_compute_metrics = True
        p95_vals = [float(m.cpu_p95_pct) for m in m_rows if m.cpu_p95_pct is not None]
        max_vals = [float(m.cpu_max_pct) for m in m_rows if m.cpu_max_pct is not None]
        if not p95_vals:
            continue
        avg_p95 = float(np.mean(p95_vals))
        peak_cpu = max(max_vals) if max_vals else avg_p95
        if avg_p95 >= 15.0 or peak_cpu >= 35.0:
            continue
        spec = INSTANCE_RIGHTSIZE_MAP.get(inst.instance_type or "")
        if spec is None:
            continue
        target_type, cur_mo, new_mo = spec
        savings = max(0.0, cur_mo - new_mo)
        _add(
            fp_key=f"ec2_rightsize|{inst.resource_id}",
            category="rightsizing",
            provider=inst.provider,
            service_name="Amazon EC2",
            region=inst.region,
            resource_id=inst.resource_id,
            resource_inventory_id=inst.id,
            cloud_account_id=inst.cloud_account_id,
            title=f"Right-size {inst.resource_id}: {inst.instance_type} → {target_type}",
            summary=(
                f"Over {len(m_rows)} days of telemetry, mean p95 CPU was {avg_p95:.1f}% "
                f"(peak {peak_cpu:.1f}%). Downsizing to {target_type} preserves headroom."
            ),
            evidence_level="metric_verified",
            est_savings=savings,
            confidence=0.86,
            explanation={
                "formula": (
                    f"${cur_mo:.2f}/mo ({inst.instance_type}) - "
                    f"${new_mo:.2f}/mo ({target_type}) = ${savings:.2f}/mo"
                ),
                "observed_days": len(m_rows),
                "mean_cpu_p95_pct": round(avg_p95, 2),
                "peak_cpu_pct": round(peak_cpu, 2),
                "assumptions": ["730 hrs/mo On-Demand baseline; memory agent recommended."],
                "limitations": ["No memory check if CWAgent memory metric is absent."],
            },
            manual_steps=[
                "Verify memory usage and burst traffic windows during peak business events.",
                f"Test workload on {target_type} in staging before modifying production.",
                "Apply instance type change manually during a maintenance window.",
            ],
        )

    # 3. Billing-only rules (NEVER call resources 'idle'!)
    latest_date = db.scalar(
        select(func.max(CostRecord.usage_date)).where(
            CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
        )
    )
    if latest_date is not None:
        win_start = latest_date - timedelta(days=29)
        total_30d = float(
            db.scalar(
                select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
                    CostRecord.org_id == org_id,
                    CostRecord.is_demo.is_(is_demo),
                    CostRecord.usage_date >= win_start,
                )
            )
            or 0
        )

        # 3a. gp2 -> gp3 storage tier signal
        gp2_30d = float(
            db.scalar(
                select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
                    CostRecord.org_id == org_id,
                    CostRecord.is_demo.is_(is_demo),
                    CostRecord.usage_date >= win_start,
                    CostRecord.usage_type.ilike("%gp2%"),
                )
            )
            or 0
        )
        if gp2_30d >= 20.0:
            est = round(gp2_30d * 0.20, 2)
            _add(
                fp_key="billing|ebs_gp2_to_gp3",
                category="storage_tier",
                provider="aws",
                service_name="Amazon EBS",
                region="multi-region",
                resource_id=None,
                resource_inventory_id=None,
                cloud_account_id=None,
                title="Evaluate migrating EBS gp2 volumes to gp3 (~20% lower rate)",
                summary=(
                    f"Billing shows ${gp2_30d:,.2f} in gp2 storage over 30 days. Migrating "
                    "standard gp2 volumes to gp3 typically reduces storage cost by ~20%."
                ),
                evidence_level="billing_only",
                est_savings=est,
                confidence=0.78,
                explanation={
                    "formula": f"${gp2_30d:.2f} (30d gp2 spend) * 20% = ${est:.2f}/mo",
                    "assumptions": ["Default gp3 baseline (3k IOPS, 125 MB/s) fits workload."],
                    "limitations": ["Billing-only; verify IOPS requirements before change."],
                },
                manual_steps=[
                    "Inventory gp2 volumes across active regions.",
                    "Confirm none require gp2-specific burst credits above 3,000 IOPS.",
                    "Modify volume type from gp2 to gp3 online manually.",
                ],
            )

        # 3b. Steady-baseline Savings Plan commitment floor
        compute_rows = db.execute(
            select(CostRecord.usage_date, func.sum(CostRecord.billed_cost))
            .where(
                CostRecord.org_id == org_id,
                CostRecord.is_demo.is_(is_demo),
                CostRecord.usage_date >= win_start,
                CostRecord.service_category == "compute",
                CostRecord.provider == "aws",
            )
            .group_by(CostRecord.usage_date)
        ).all()
        if len(compute_rows) >= 20:
            daily_vals = [float(v or 0) for _, v in compute_rows]
            p10_daily = float(np.quantile(daily_vals, 0.10))
            if p10_daily >= 20.0:
                eligible_monthly = p10_daily * 30.0
                est_sp = round(eligible_monthly * 0.22, 2)
                _add(
                    fp_key="billing|aws_compute_savings_plan",
                    category="commitment_sp",
                    provider="aws",
                    service_name="Amazon EC2",
                    region="global",
                    resource_id=None,
                    resource_inventory_id=None,
                    cloud_account_id=None,
                    title="Evaluate Compute Savings Plan for steady baseline spend",
                    summary=(
                        f"Your 10th-percentile AWS compute spend floor is ${p10_daily:,.2f}/day "
                        f"(${eligible_monthly:,.2f}/mo). A conservative 1-yr No-Upfront commitment "
                        "may reduce baseline rates by ~22%."
                    ),
                    evidence_level="billing_only",
                    est_savings=est_sp,
                    confidence=0.72,
                    explanation={
                        "formula": (
                            f"${p10_daily:.2f}/day (p10) * 30 * 22% = ${est_sp:.2f}/mo"
                        ),
                        "assumptions": ["Conservative 22% 1-year Compute Savings Plan discount."],
                        "limitations": ["Billing-only; model lock-in risk in What-If Simulator."],
                    },
                    manual_steps=[
                        "Check AWS Billing Console Savings Plan Utilization & Coverage.",
                        "Confirm expected 12-month minimum compute footprint with Engineering.",
                        "Start with 60–70% of the p10 floor to avoid over-commitment.",
                    ],
                )

        # 3c. Explicit telemetry gap notice when compute billing exists without metrics
        if total_30d > 0 and not has_any_compute_metrics:
            _add(
                fp_key="billing|telemetry_gap_compute",
                category="telemetry_gap",
                provider="aws",
                service_name="CloudWatch Telemetry",
                region="global",
                resource_id=None,
                resource_inventory_id=None,
                cloud_account_id=None,
                title="Connect CloudWatch / utilization telemetry for right-sizing",
                summary=(
                    "CLOUDGUARD detected billing records without instance utilization metrics. "
                    "We never claim resources are idle solely from billing data."
                ),
                evidence_level="billing_only",
                est_savings=0.0,
                confidence=1.0,
                explanation={
                    "formula": "No savings estimated until real CPU/network metrics are ingested.",
                    "assumptions": ["Read-only cloudwatch:GetMetricData permission required."],
                    "limitations": ["Billing alone cannot distinguish idle vs. steady load."],
                },
                manual_steps=[
                    "Attach read-only IAM policy with cloudwatch:GetMetricData.",
                    "Run a telemetry sync in Cloud Accounts to unlock metric_verified insights.",
                ],
            )

    new_saved = 0
    for rec in candidates:
        if rec.fingerprint in existing_fps:
            continue
        existing_fps.add(rec.fingerprint)
        db.add(rec)
        new_saved += 1

    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="recommendations.analyzed",
        entity_type="organization",
        entity_id=org_id,
        metadata={"scope": dataset_scope, "detected": len(candidates), "new_saved": new_saved},
        ip_address=ip_address,
    )
    db.commit()

    mv_count = sum(1 for c in candidates if c.evidence_level == "metric_verified")
    bo_count = sum(1 for c in candidates if c.evidence_level == "billing_only")
    return OptimizeAnalyzeResponse(
        dataset_scope=dataset_scope,
        total_detected=len(candidates),
        new_saved=new_saved,
        metric_verified_count=mv_count,
        billing_only_count=bo_count,
        message=(
            f"Found {len(candidates)} recommendations ({mv_count} metric_verified, "
            f"{bo_count} billing_only; {new_saved} newly saved)."
        ),
    )


def list_recommendations(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    evidence_level: EvidenceLevelLiteral | None = None,
    status: RecStatusLiteral | None = None,
) -> list[RecommendationResponse]:
    stmt = select(Recommendation).where(
        Recommendation.org_id == org_id,
        Recommendation.is_demo.is_(dataset_scope == "demo"),
    )
    if evidence_level:
        stmt = stmt.where(Recommendation.evidence_level == evidence_level)
    if status:
        stmt = stmt.where(Recommendation.status == status)
    rows = db.scalars(stmt.order_by(Recommendation.estimated_monthly_savings.desc())).all()
    return [_to_dto(r) for r in rows]


def update_recommendation_status(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    rec_id: UUID,
    payload: RecommendationUpdateRequest,
    ip_address: str | None = None,
) -> RecommendationResponse:
    row = db.scalar(
        select(Recommendation).where(Recommendation.id == rec_id, Recommendation.org_id == org_id)
    )
    if row is None:
        raise NotFoundError("Recommendation not found.")

    row.status = payload.status
    if payload.status in ("accepted", "implemented_manual"):
        stage = "accepted" if payload.status == "accepted" else "realized"
        already = db.scalar(
            select(SavingsLedger).where(
                SavingsLedger.org_id == org_id,
                SavingsLedger.recommendation_id == row.id,
                SavingsLedger.stage == stage,
            )
        )
        if already is None:
            db.add(
                SavingsLedger(
                    org_id=org_id,
                    recommendation_id=row.id,
                    recorded_by=user_id,
                    stage=stage,
                    monthly_amount=row.estimated_monthly_savings,
                    effective_date=date.today(),
                    notes=payload.notes,
                    is_demo=row.is_demo,
                )
            )

    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="recommendation.status_updated",
        entity_type="recommendation",
        entity_id=row.id,
        metadata={"status": row.status},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(row)
    return _to_dto(row)


def get_savings_summary(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
) -> SavingsSummaryResponse:
    is_demo = dataset_scope == "demo"
    open_rows = db.scalars(
        select(Recommendation).where(
            Recommendation.org_id == org_id,
            Recommendation.is_demo.is_(is_demo),
            Recommendation.status.in_(("open", "in_review")),
        )
    ).all()
    accepted_sum = float(
        db.scalar(
            select(func.coalesce(func.sum(SavingsLedger.monthly_amount), 0)).where(
                SavingsLedger.org_id == org_id,
                SavingsLedger.is_demo.is_(is_demo),
                SavingsLedger.stage == "accepted",
            )
        )
        or 0
    )
    accepted_cnt = int(
        db.scalar(
            select(func.count(SavingsLedger.id)).where(
                SavingsLedger.org_id == org_id,
                SavingsLedger.is_demo.is_(is_demo),
                SavingsLedger.stage == "accepted",
            )
        )
        or 0
    )
    realized_sum = float(
        db.scalar(
            select(func.coalesce(func.sum(SavingsLedger.monthly_amount), 0)).where(
                SavingsLedger.org_id == org_id,
                SavingsLedger.is_demo.is_(is_demo),
                SavingsLedger.stage == "realized",
            )
        )
        or 0
    )
    realized_cnt = int(
        db.scalar(
            select(func.count(SavingsLedger.id)).where(
                SavingsLedger.org_id == org_id,
                SavingsLedger.is_demo.is_(is_demo),
                SavingsLedger.stage == "realized",
            )
        )
        or 0
    )

    return SavingsSummaryResponse(
        dataset_scope=dataset_scope,
        identified_monthly_savings=round(
            sum(float(r.estimated_monthly_savings) for r in open_rows), 2
        ),
        accepted_monthly_savings=round(accepted_sum, 2),
        realized_monthly_savings=round(realized_sum, 2),
        open_count=len(open_rows),
        accepted_count=accepted_cnt,
        realized_count=realized_cnt,
    )
