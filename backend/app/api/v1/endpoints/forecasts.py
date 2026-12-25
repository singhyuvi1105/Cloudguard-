from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.schemas.billing import DatasetScopeLiteral
from app.schemas.forecast import (
    ForecastTrainRequest,
    ForecastTrainResponse,
    ForecastViewResponse,
    ModelRunResponse,
    SimulationResponse,
    SimulationRunRequest,
)
from app.services.forecast_service import (
    get_forecast_view,
    list_model_runs,
    train_and_forecast,
)
from app.services.simulation_service import (
    delete_simulation,
    list_simulations,
    run_what_if_simulation,
)

router = APIRouter(tags=["AI Forecasting & Simulations"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/forecasts", response_model=ForecastViewResponse)
def get_forecasts(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    horizon_days: int = Query(default=30),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> ForecastViewResponse:
    return get_forecast_view(db, ctx.org.id, dataset_scope, horizon_days=horizon_days)


@router.get("/forecasts/models", response_model=list[ModelRunResponse])
def get_model_runs(
    dataset_scope: DatasetScopeLiteral = Query(default="demo"),
    horizon_days: int | None = Query(default=None),
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[ModelRunResponse]:
    return list_model_runs(db, ctx.org.id, dataset_scope, horizon_days=horizon_days)


@router.post("/forecasts/train", response_model=ForecastTrainResponse, status_code=201)
def train_forecast(
    payload: ForecastTrainRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> ForecastTrainResponse:
    return train_and_forecast(
        db,
        org_id=ctx.org.id,
        user_id=ctx.user.id,
        dataset_scope=payload.dataset_scope,
        horizon_days=payload.horizon_days,
        ip_address=_client_ip(request),
    )


@router.get("/simulations", response_model=list[SimulationResponse])
def get_simulations(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[SimulationResponse]:
    return list_simulations(db, ctx.org.id)


@router.post("/simulations/run", response_model=SimulationResponse)
def run_simulation(
    payload: SimulationRunRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> SimulationResponse:
    return run_what_if_simulation(
        db, org_id=ctx.org.id, user_id=ctx.user.id, payload=payload
    )


@router.delete("/simulations/{scenario_id}")
def remove_simulation(
    scenario_id: UUID,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    delete_simulation(db, ctx.org.id, scenario_id)
    return {"status": "deleted"}
