from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

DatasetScopeLiteral = Literal["real", "demo"]
GranularityLiteral = Literal["daily", "weekly", "monthly"]


class CsvPreviewResponse(BaseModel):
    file_name: str
    total_rows_sampled: int
    detected_columns: list[str]
    missing_required_columns: list[str]
    mapped_columns: dict[str, str]
    sample_rows: list[dict[str, str]]
    can_import: bool


class ImportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_type: str
    file_name: str | None
    status: str
    total_rows: int
    inserted_rows: int
    skipped_duplicates: int
    error_rows: int
    error_summary_json: list[dict[str, Any]]
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class DemoSeedResponse(BaseModel):
    job_id: UUID
    cost_records_inserted: int
    inventory_items_inserted: int
    metrics_rows_inserted: int
    date_start: date
    date_end: date
    is_demo: bool = True
    message: str


class DemoResetResponse(BaseModel):
    deleted_cost_records: int
    deleted_inventory_items: int
    deleted_metrics_rows: int
    deleted_demo_accounts: int
    message: str


class DashboardSummaryResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    period_start: date
    period_end: date
    total_spend: float
    prior_period_spend: float
    delta_pct: float | None
    daily_avg: float
    mtd_spend: float
    active_anomalies: int
    estimated_monthly_savings: float | None
    budget_utilization_pct: float | None
    record_count: int
    provider_count: int
    has_data: bool


class SpendTrendPoint(BaseModel):
    period: str
    cost: float


class SpendTrendResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    granularity: GranularityLiteral
    points: list[SpendTrendPoint]


class BreakdownItem(BaseModel):
    name: str
    cost: float
    share_pct: float


class DashboardBreakdownResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    total_spend: float
    by_provider: list[BreakdownItem]
    by_service: list[BreakdownItem]
