from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    read_only_verified: bool
    has_telemetry_access: bool
    details: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None


@dataclass(frozen=True)
class NormalizedCostItem:
    usage_date: date
    provider: str
    service_name: str
    region: str
    billed_cost: Decimal
    effective_cost: Decimal
    currency: str = "USD"
    usage_type: str | None = None


class CloudProviderAdapter(ABC):
    """Strictly read-only port implemented per cloud provider."""

    provider: str

    @abstractmethod
    def verify_connection(self) -> VerifyResult:
        """Verify delegated read-only permissions without modifying any resource."""

    @abstractmethod
    def fetch_daily_costs(self, start_date: date, end_date: date) -> list[NormalizedCostItem]:
        """Retrieve daily aggregated cost records in [start_date, end_date]."""
