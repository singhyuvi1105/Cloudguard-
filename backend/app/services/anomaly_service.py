from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.ml.anomaly import detect_slice_anomalies
from app.models import (
    Anomaly,
    CostRecord,
    MLModelRun,
    Notification,
    Organization,
)
from app.schemas.anomaly import (
    AnomalyDetectResponse,
    AnomalyResponse,
    AnomalyStatusLiteral,
    AnomalyUpdateRequest,
    SeverityLiteral,
)
from app.schemas.billing import DatasetScopeLiteral
from app.services.audit_service import record_audit_event


def _to_response(row: Anomaly) -> AnomalyResponse:
    return AnomalyResponse(
        id=row.id,
        detected_date=row.detected_date,
        scope_type=row.scope_type,
        provider=row.provider,
        service_name=row.service_name,
        region=row.region,
        actual_cost=round(float(row.actual_cost), 2),
        expected_cost=round(float(row.expected_cost), 2),
        variance_amount=round(float(row.variance_amount), 2),
        variance_pct=round(float(row.variance_pct), 1),
        anomaly_score=round(float(row.anomaly_score), 4),
        severity=row.severity,  # type: ignore[arg-type]
        driver_type=row.driver_type,
        explanation_json=row.explanation_json,
        status=row.status,  # type: ignore[arg-type]
        resolution_note=row.resolution_note,
        is_demo=row.is_demo,
        created_at=row.created_at,
    )


def run_anomaly_detection(
    db: Session,
    *,
    org: Organization,
    user_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    min_impact_override: float | None = None,
    ip_address: str | None = None,
) -> AnomalyDetectResponse:
    is_demo = dataset_scope == "demo"
    min_impact = (
        float(min_impact_override)
        if min_impact_override is not None
        else float(org.anomaly_min_impact)
    )

    rows = db.execute(
        select(
            CostRecord.usage_date,
            CostRecord.provider,
            CostRecord.service_name,
            CostRecord.region,
            func.sum(CostRecord.billed_cost).label("billed_cost"),
            func.sum(CostRecord.usage_quantity).label("usage_quantity"),
        )
        .where(CostRecord.org_id == org.id, CostRecord.is_demo.is_(is_demo))
        .group_by(
            CostRecord.usage_date,
            CostRecord.provider,
            CostRecord.service_name,
            CostRecord.region,
        )
        .order_by(CostRecord.usage_date.asc())
    ).all()

    today = date.today()
    if not rows:
        run = MLModelRun(
            org_id=org.id,
            model_task="anomaly",
            target_scope="service",
            target_key="all",
            algorithm="MAD+IsolationForest",
            data_source_scope=dataset_scope,
            train_start=today,
            train_end=today,
            test_start=today,
            test_end=today,
            n_train_rows=0,
            is_active=False,
            status="insufficient_data",
            error_message="No cost records found for selected dataset scope.",
        )
        db.add(run)
        db.commit()
        return AnomalyDetectResponse(
            run_id=run.id,
            dataset_scope=dataset_scope,
            slices_evaluated=0,
            anomalies_detected=0,
            new_anomalies_saved=0,
            notifications_created=0,
            message="No billing records found for this scope.",
        )

    df = pd.DataFrame(
        rows,
        columns=[
            "usage_date",
            "provider",
            "service_name",
            "region",
            "billed_cost",
            "usage_quantity",
        ],
    )
    min_d = pd.to_datetime(df["usage_date"]).min().date()
    max_d = pd.to_datetime(df["usage_date"]).max().date()

    run = MLModelRun(
        org_id=org.id,
        model_task="anomaly",
        target_scope="service",
        target_key="all",
        algorithm="MAD+IsolationForest",
        data_source_scope=dataset_scope,
        train_start=min_d,
        train_end=max_d,
        test_start=min_d,
        test_end=max_d,
        n_train_rows=len(df),
        params_json={"min_impact_usd": min_impact, "baseline_window_days": 28},
        features_json=[
            "billed_cost",
            "pct_change_1d",
            "ratio_7d",
            "ratio_28d",
            "dow_sin",
            "dow_cos",
        ],
        is_active=True,
        status="running",
    )
    db.add(run)
    db.flush()

    existing_keys = set(
        db.execute(
            select(
                Anomaly.detected_date,
                Anomaly.scope_type,
                Anomaly.provider,
                Anomaly.service_name,
                Anomaly.region,
            ).where(Anomaly.org_id == org.id, Anomaly.is_demo.is_(is_demo))
        ).all()
    )

    total_detected = 0
    new_saved = 0
    notif_created = 0
    slices_evaluated = 0

    for (prov, svc, reg), slice_df in df.groupby(["provider", "service_name", "region"]):
        slices_evaluated += 1
        findings = detect_slice_anomalies(
            slice_df[["usage_date", "billed_cost", "usage_quantity"]],
            scope_type="service",
            provider=str(prov),
            service_name=str(svc),
            region=str(reg),
            min_impact_usd=min_impact,
        )
        total_detected += len(findings)
        for f in findings:
            dedup_key = (f.detected_date, f.scope_type, f.provider, f.service_name, f.region)
            if dedup_key in existing_keys:
                continue
            existing_keys.add(dedup_key)

            row = Anomaly(
                org_id=org.id,
                ml_run_id=run.id,
                detected_date=f.detected_date,
                scope_type=f.scope_type,
                provider=f.provider,
                service_name=f.service_name,
                region=f.region,
                actual_cost=Decimal(str(f.actual_cost)),
                expected_cost=Decimal(str(f.expected_cost)),
                variance_amount=Decimal(str(f.variance_amount)),
                variance_pct=Decimal(str(f.variance_pct)),
                anomaly_score=Decimal(str(f.anomaly_score)),
                severity=f.severity,
                driver_type=f.driver_type,
                explanation_json=f.explanation,
                status="open",
                is_demo=is_demo,
            )
            db.add(row)
            new_saved += 1

            if f.severity in ("high", "critical"):
                db.add(
                    Notification(
                        org_id=org.id,
                        user_id=None,
                        type="anomaly",
                        severity=f.severity,
                        title=f"{f.severity.upper()} anomaly in {f.service_name}",
                        body=str(f.explanation.get("summary", "")),
                        link_path="/anomalies",
                    )
                )
                notif_created += 1

    run.status = "completed"
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user_id,
        action="anomaly.detection_run",
        entity_type="ml_model_run",
        entity_id=run.id,
        metadata={
            "scope": dataset_scope,
            "slices": slices_evaluated,
            "detected": total_detected,
            "new_saved": new_saved,
        },
        ip_address=ip_address,
    )
    db.commit()

    return AnomalyDetectResponse(
        run_id=run.id,
        dataset_scope=dataset_scope,
        slices_evaluated=slices_evaluated,
        anomalies_detected=total_detected,
        new_anomalies_saved=new_saved,
        notifications_created=notif_created,
        message=(
            f"Evaluated {slices_evaluated} service/region slices: "
            f"{total_detected} anomalies detected ({new_saved} newly recorded)."
        ),
    )


def list_anomalies(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    *,
    severity: SeverityLiteral | None = None,
    status: AnomalyStatusLiteral | None = None,
) -> list[AnomalyResponse]:
    stmt = select(Anomaly).where(
        Anomaly.org_id == org_id,
        Anomaly.is_demo.is_(dataset_scope == "demo"),
    )
    if severity:
        stmt = stmt.where(Anomaly.severity == severity)
    if status:
        stmt = stmt.where(Anomaly.status == status)
    rows = db.scalars(
        stmt.order_by(Anomaly.detected_date.desc(), Anomaly.variance_amount.desc())
    ).all()
    return [_to_response(r) for r in rows]


def update_anomaly_status(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    anomaly_id: UUID,
    payload: AnomalyUpdateRequest,
    ip_address: str | None = None,
) -> AnomalyResponse:
    row = db.scalar(select(Anomaly).where(Anomaly.id == anomaly_id, Anomaly.org_id == org_id))
    if row is None:
        raise NotFoundError("Anomaly not found.")
    row.status = payload.status
    if payload.resolution_note is not None:
        row.resolution_note = payload.resolution_note
    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="anomaly.status_updated",
        entity_type="anomaly",
        entity_id=row.id,
        metadata={"status": row.status},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(row)
    return _to_response(row)
