from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pandas as pd
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.ml.forecasting import run_leak_free_forecast
from app.models import CostRecord, Forecast, MLModelRun, Notification
from app.schemas.billing import DatasetScopeLiteral
from app.schemas.forecast import (
    ForecastSeriesPoint,
    ForecastTrainResponse,
    ForecastViewResponse,
    ModelRunResponse,
)
from app.services.audit_service import record_audit_event


def _run_to_dto(r: MLModelRun) -> ModelRunResponse:
    return ModelRunResponse(
        id=r.id,
        model_task=r.model_task,
        target_scope=r.target_scope,
        target_key=r.target_key,
        horizon_days=r.horizon_days,
        algorithm=r.algorithm,
        data_source_scope=r.data_source_scope,
        train_start=r.train_start,
        train_end=r.train_end,
        test_start=r.test_start,
        test_end=r.test_end,
        n_train_rows=r.n_train_rows,
        mae=float(r.mae) if r.mae is not None else None,
        rmse=float(r.rmse) if r.rmse is not None else None,
        smape=float(r.smape) if r.smape is not None else None,
        wape=float(r.wape) if r.wape is not None else None,
        baseline_wape=float(r.baseline_wape) if r.baseline_wape is not None else None,
        beats_baseline=r.beats_baseline,
        coverage_80_pct=float(r.coverage_80_pct) if r.coverage_80_pct is not None else None,
        is_active=r.is_active,
        status=r.status,
        error_message=r.error_message,
        created_at=r.created_at,
    )


def train_and_forecast(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    horizon_days: int,
    ip_address: str | None = None,
) -> ForecastTrainResponse:
    if horizon_days not in (7, 30, 90):
        raise AppError("INVALID_HORIZON", "Horizon must be 7, 30, or 90 days.", status_code=400)

    is_demo = dataset_scope == "demo"
    rows = db.execute(
        select(CostRecord.usage_date, func.sum(CostRecord.billed_cost).label("billed_cost"))
        .where(CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo))
        .group_by(CostRecord.usage_date)
        .order_by(CostRecord.usage_date.asc())
    ).all()

    df = (
        pd.DataFrame(rows, columns=["usage_date", "billed_cost"])
        if rows
        else pd.DataFrame(columns=["usage_date", "billed_cost"])
    )
    bundle = run_leak_free_forecast(df, horizon_days)

    if bundle.status == "insufficient_data":
        today = date.today()
        run = MLModelRun(
            org_id=org_id,
            model_task="forecast",
            target_scope="org_total",
            target_key="all",
            horizon_days=horizon_days,
            algorithm="insufficient_data",
            data_source_scope=dataset_scope,
            train_start=today,
            train_end=today,
            test_start=today,
            test_end=today,
            n_train_rows=len(df),
            is_active=False,
            status="insufficient_data",
            error_message=bundle.message,
        )
        db.add(run)
        db.commit()
        return ForecastTrainResponse(
            status="insufficient_data",
            horizon_days=horizon_days,
            winner_algorithm=None,
            runs=[_run_to_dto(run)],
            points_saved=0,
            message=bundle.message,
        )

    # Deactivate prior runs for this exact scope + horizon
    db.execute(
        update(MLModelRun)
        .where(
            MLModelRun.org_id == org_id,
            MLModelRun.model_task == "forecast",
            MLModelRun.data_source_scope == dataset_scope,
            MLModelRun.horizon_days == horizon_days,
            MLModelRun.is_active.is_(True),
        )
        .values(is_active=False)
    )

    saved_runs: list[MLModelRun] = []
    winner_run: MLModelRun | None = None
    for ev in bundle.evaluations:
        r = MLModelRun(
            org_id=org_id,
            model_task="forecast",
            target_scope="org_total",
            target_key="all",
            horizon_days=horizon_days,
            algorithm=ev.algorithm,
            data_source_scope=dataset_scope,
            train_start=ev.train_start,
            train_end=ev.train_end,
            test_start=ev.test_start,
            test_end=ev.test_end,
            n_train_rows=ev.n_train_rows,
            mae=Decimal(str(ev.mae)),
            rmse=Decimal(str(ev.rmse)),
            smape=Decimal(str(ev.smape)),
            wape=Decimal(str(ev.wape)),
            baseline_wape=Decimal(str(ev.baseline_wape)),
            beats_baseline=ev.beats_baseline,
            coverage_80_pct=Decimal(str(ev.coverage_80_pct)),
            params_json=ev.params,
            features_json=ev.features,
            is_active=ev.is_winner,
            status="completed",
        )
        db.add(r)
        db.flush()
        saved_runs.append(r)
        if ev.is_winner:
            winner_run = r

    assert winner_run is not None
    for pt in bundle.points:
        db.add(
            Forecast(
                org_id=org_id,
                ml_run_id=winner_run.id,
                target_scope="org_total",
                target_key="all",
                horizon_days=horizon_days,
                forecast_date=pt.forecast_date,
                predicted_cost=Decimal(str(pt.predicted_cost)),
                lower_80=Decimal(str(pt.lower_80)),
                upper_80=Decimal(str(pt.upper_80)),
                lower_95=Decimal(str(pt.lower_95)),
                upper_95=Decimal(str(pt.upper_95)),
                is_demo=is_demo,
            )
        )

    db.add(
        Notification(
            org_id=org_id,
            user_id=None,
            type="forecast_ready",
            severity="info",
            title=f"{horizon_days}-day forecast updated ({bundle.winner_algorithm})",
            body=bundle.message,
            link_path="/forecasting",
        )
    )
    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="forecast.trained",
        entity_type="ml_model_run",
        entity_id=winner_run.id,
        metadata={
            "scope": dataset_scope,
            "horizon_days": horizon_days,
            "winner": bundle.winner_algorithm,
        },
        ip_address=ip_address,
    )
    db.commit()

    return ForecastTrainResponse(
        status="completed",
        horizon_days=horizon_days,
        winner_algorithm=bundle.winner_algorithm,
        runs=[_run_to_dto(r) for r in saved_runs],
        points_saved=len(bundle.points),
        message=bundle.message,
    )


def get_forecast_view(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    horizon_days: int = 30,
) -> ForecastViewResponse:
    is_demo = dataset_scope == "demo"
    active_run = db.scalar(
        select(MLModelRun)
        .where(
            MLModelRun.org_id == org_id,
            MLModelRun.model_task == "forecast",
            MLModelRun.data_source_scope == dataset_scope,
            MLModelRun.horizon_days == horizon_days,
            MLModelRun.is_active.is_(True),
        )
        .order_by(MLModelRun.created_at.desc())
    )

    latest_date = db.scalar(
        select(func.max(CostRecord.usage_date)).where(
            CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
        )
    )
    series: list[ForecastSeriesPoint] = []
    if latest_date is not None:
        hist_start = latest_date - timedelta(days=min(60, max(30, horizon_days)) - 1)
        hist_rows = db.execute(
            select(CostRecord.usage_date, func.sum(CostRecord.billed_cost))
            .where(
                CostRecord.org_id == org_id,
                CostRecord.is_demo.is_(is_demo),
                CostRecord.usage_date >= hist_start,
            )
            .group_by(CostRecord.usage_date)
            .order_by(CostRecord.usage_date.asc())
        ).all()
        for d, total in hist_rows:
            series.append(
                ForecastSeriesPoint(date=d, actual_cost=round(float(total or 0), 2))
            )

    projected_total = 0.0
    if active_run is not None:
        f_rows = db.scalars(
            select(Forecast)
            .where(Forecast.ml_run_id == active_run.id)
            .order_by(Forecast.forecast_date.asc())
        ).all()
        for pt in f_rows:
            val = round(float(pt.predicted_cost), 2)
            projected_total += val
            series.append(
                ForecastSeriesPoint(
                    date=pt.forecast_date,
                    predicted_cost=val,
                    lower_80=round(float(pt.lower_80), 2),
                    upper_80=round(float(pt.upper_80), 2),
                    lower_95=round(float(pt.lower_95), 2),
                    upper_95=round(float(pt.upper_95), 2),
                )
            )

    return ForecastViewResponse(
        dataset_scope=dataset_scope,
        horizon_days=horizon_days,
        active_model=_run_to_dto(active_run) if active_run else None,
        series=series,
        projected_total=round(projected_total, 2),
    )


def list_model_runs(
    db: Session,
    org_id: UUID,
    dataset_scope: DatasetScopeLiteral,
    horizon_days: int | None = None,
) -> list[ModelRunResponse]:
    stmt = select(MLModelRun).where(
        MLModelRun.org_id == org_id,
        MLModelRun.model_task == "forecast",
        MLModelRun.data_source_scope == dataset_scope,
    )
    if horizon_days is not None:
        stmt = stmt.where(MLModelRun.horizon_days == horizon_days)
    rows = db.scalars(stmt.order_by(MLModelRun.created_at.desc()).limit(30)).all()
    return [_run_to_dto(r) for r in rows]
