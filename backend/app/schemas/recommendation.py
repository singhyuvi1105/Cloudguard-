from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.billing import DatasetScopeLiteral

EvidenceLevelLiteral = Literal["metric_verified", "billing_only"]
RecStatusLiteral = Literal["open", "in_review", "accepted", "dismissed", "implemented_manual"]


class OptimizeAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_scope: DatasetScopeLiteral = "demo"


class OptimizeAnalyzeResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    total_detected: int
    new_saved: int
    metric_verified_count: int
    billing_only_count: int
    message: str


class RecommendationResponse(BaseModel):
    id: UUID
    category: str
    provider: str
    service_name: str
    region: str
    resource_id: str | None
    title: str
    summary: str
    evidence_level: EvidenceLevelLiteral
    estimated_monthly_savings: float
    confidence_score: float
    explanation_json: dict[str, Any]
    manual_steps_json: list[str]
    status: RecStatusLiteral
    is_read_only: bool = True
    is_demo: bool
    created_at: datetime


class RecommendationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RecStatusLiteral
    notes: str | None = Field(default=None, max_length=500)


class SavingsSummaryResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    identified_monthly_savings: float
    accepted_monthly_savings: float
    realized_monthly_savings: float
    open_count: int
    accepted_count: int
    realized_count: int
