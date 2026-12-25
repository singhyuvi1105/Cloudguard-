from __future__ import annotations

from datetime import date

from app.providers.base import CloudProviderAdapter, NormalizedCostItem, VerifyResult


class GCPPlannedAdapter(CloudProviderAdapter):
    """Architecture-ready GCP BigQuery Billing Export read-only interface (planned)."""

    provider = "gcp"

    def verify_connection(self) -> VerifyResult:
        return VerifyResult(
            ok=False,
            read_only_verified=False,
            has_telemetry_access=False,
            error_message=(
                "GCP live adapter is planned. Import GCP billing exports via CSV in the meantime."
            ),
        )

    def fetch_daily_costs(self, start_date: date, end_date: date) -> list[NormalizedCostItem]:
        raise NotImplementedError("GCP live billing sync is planned for a future release.")
