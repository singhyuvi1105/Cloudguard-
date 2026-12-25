from __future__ import annotations

from datetime import date

from app.providers.base import CloudProviderAdapter, NormalizedCostItem, VerifyResult


class AzurePlannedAdapter(CloudProviderAdapter):
    """Architecture-ready Azure Cost Management read-only interface (planned)."""

    provider = "azure"

    def verify_connection(self) -> VerifyResult:
        return VerifyResult(
            ok=False,
            read_only_verified=False,
            has_telemetry_access=False,
            error_message=(
                "Azure live adapter is planned. Import Azure billing CSV exports meanwhile."
            ),
        )

    def fetch_daily_costs(self, start_date: date, end_date: date) -> list[NormalizedCostItem]:
        raise NotImplementedError("Azure live billing sync is planned for a future release.")
