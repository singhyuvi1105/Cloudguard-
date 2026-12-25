from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.billing import DatasetScopeLiteral


class ForecastTrainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_scope: DatasetScopeLiteral = "demo"
    horizon_days: int = Field(default=30)


class ModelRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    model_task: str
    target_scope: str
    target_key: str
    horizon_days: int | None
    algorithm: str
    data_source_scope: str
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    n_train_rows: int
    mae: float | None
    rmse: float | None
    smape: float | None
    wape: float | None
    baseline_wape: float | None
    beats_baseline: bool | None
    coverage_80_pct: float | None
    is_active: bool
    status: str
    error_message: str | None
    created_at: datetime


class ForecastTrainResponse(BaseModel):
    status: str
    horizon_days: int
    winner_algorithm: str | None
    runs: list[ModelRunResponse]
    points_saved: int
    message: str


class ForecastSeriesPoint(BaseModel):
    date: date
    actual_cost: float | None = None
    predicted_cost: float | None = None
    lower_80: float | None = None
    upper_80: float | None = None
    lower_95: float | None = None
    upper_95: float | None = None


class ForecastViewResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    horizon_days: int
    active_model: ModelRunResponse | None
    series: list[ForecastSeriesPoint]
    projected_total: float


class SimulationRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="Custom Scenario", min_length=2, max_length=140)
    description: str | None = Field(default=None, max_length=500)
    dataset_scope: DatasetScopeLiteral = "demo"
    baseline_period_days: int = Field(default=30, ge=7, le=180)
    monthly_growth_pct: float = Field(default=0.0, ge=-50.0, le=200.0)
    savings_plan_shift_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    savings_plan_discount_pct: float = Field(default=28.0, ge=0.0, le=60.0)
    rightsizing_savings_pct: float = Field(default=0.0, ge=0.0, le=60.0)
    storage_tier_shift_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    save_scenario: bool = False


class SimulationResponse(BaseModel):
    id: UUID | None = None
    name: str
    dataset_scope: str
    baseline_monthly_cost: float
    projected_monthly_cost: float
    monthly_delta: float
    annualized_delta: float
    breakdown: dict[str, Any]
    created_at: datetime | None = None
