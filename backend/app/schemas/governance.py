from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.billing import DatasetScopeLiteral

BudgetScopeLiteral = Literal["org", "provider", "account", "service", "team", "project"]
ReportTypeLiteral = Literal[
    "monthly_summary", "savings_report", "anomaly_digest", "cost_export_csv"
]
ReportFormatLiteral = Literal["pdf", "csv"]


class BudgetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    scope_type: BudgetScopeLiteral = "org"
    scope_value: str | None = Field(default=None, max_length=120)
    monthly_limit: float = Field(gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    thresholds_pct: list[int] = Field(default_factory=lambda: [50, 75, 90, 100])
    forecast_alert_enabled: bool = True
    dataset_scope: DatasetScopeLiteral = "demo"


class BudgetResponse(BaseModel):
    id: UUID
    name: str
    scope_type: str
    scope_value: str | None
    monthly_limit: float
    currency: str
    thresholds_pct: list[int]
    current_spend: float
    utilization_pct: float
    is_active: bool
    is_demo: bool
    created_at: datetime


class BudgetAlertResponse(BaseModel):
    id: UUID
    budget_id: UUID
    billing_month: date
    threshold_pct: int
    alert_type: str
    actual_spend: float
    utilization_pct: float
    triggered_at: datetime


class BudgetEvaluateResponse(BaseModel):
    budgets_evaluated: int
    new_alerts_triggered: int
    notifications_created: int


class NotificationResponse(BaseModel):
    id: UUID
    type: str
    severity: str
    title: str
    body: str
    link_path: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class ReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: ReportTypeLiteral = "monthly_summary"
    format: ReportFormatLiteral = "pdf"
    dataset_scope: DatasetScopeLiteral = "demo"
    period_start: date | None = None
    period_end: date | None = None


class ReportResponse(BaseModel):
    id: UUID
    report_type: str
    format: str
    period_start: date
    period_end: date
    dataset_scope: str
    file_size_bytes: int | None
    status: str
    created_at: datetime
    completed_at: datetime | None
