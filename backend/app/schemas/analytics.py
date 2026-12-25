from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.billing import BreakdownItem, DatasetScopeLiteral, GranularityLiteral

BreakdownDimLiteral = Literal["provider", "service", "region", "category", "team", "project"]
SortFieldLiteral = Literal["usage_date", "billed_cost", "provider", "service_name"]


class AnalyticsTimeseriesPoint(BaseModel):
    period: str
    cost: float


class AnalyticsTimeseriesResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    granularity: GranularityLiteral
    points: list[AnalyticsTimeseriesPoint]
    total_spend: float


class AnalyticsBreakdownResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    dimension: BreakdownDimLiteral
    period_start: date
    period_end: date
    total_spend: float
    items: list[BreakdownItem]


class MoverItem(BaseModel):
    name: str
    current_spend: float
    prior_spend: float
    delta_amount: float
    delta_pct: float | None


class AnalyticsMoversResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    period_start: date
    period_end: date
    risers: list[MoverItem]
    fallers: list[MoverItem]


class AllocationItem(BaseModel):
    name: str
    cost: float
    share_pct: float
    is_unallocated: bool = False


class AnalyticsAllocationResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    total_spend: float
    unallocated_spend: float
    unallocated_pct: float
    by_team: list[AllocationItem]
    by_project: list[AllocationItem]


class MultiCloudCategoryRow(BaseModel):
    category: str
    aws: float
    azure: float
    gcp: float
    total: float


class MultiCloudComparisonResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    provider_totals: dict[str, float]
    categories: list[MultiCloudCategoryRow]


class CostLedgerRow(BaseModel):
    id: UUID
    usage_date: date
    provider: str
    service_name: str
    service_category: str
    region: str
    resource_id: str | None
    billed_cost: float
    effective_cost: float
    currency: str
    team_name: str | None
    project_name: str | None
    data_source: str


class CostLedgerPageResponse(BaseModel):
    dataset_scope: DatasetScopeLiteral
    total_rows: int
    limit: int
    offset: int
    items: list[CostLedgerRow]
