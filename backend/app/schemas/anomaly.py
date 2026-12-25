from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.billing import DatasetScopeLiteral

SeverityLiteral = Literal["low", "medium", "high", "critical"]
AnomalyStatusLiteral = Literal["open", "acknowledged", "resolved", "false_positive"]


class AnomalyDetectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_scope: DatasetScopeLiteral = "demo"
    min_impact_usd: float | None = Field(default=None, ge=0, le=100000)


class AnomalyDetectResponse(BaseModel):
    run_id: UUID
    dataset_scope: DatasetScopeLiteral
    slices_evaluated: int
    anomalies_detected: int
    new_anomalies_saved: int
    notifications_created: int
    message: str


class AnomalyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    detected_date: date
    scope_type: str
    provider: str | None
    service_name: str | None
    region: str | None
    actual_cost: float
    expected_cost: float
    variance_amount: float
    variance_pct: float
    anomaly_score: float
    severity: SeverityLiteral
    driver_type: str
    explanation_json: dict[str, Any]
    status: AnomalyStatusLiteral
    resolution_note: str | None
    is_demo: bool
    created_at: datetime


class AnomalyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AnomalyStatusLiteral
    resolution_note: str | None = Field(default=None, max_length=1000)
