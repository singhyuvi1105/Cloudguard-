from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    CreatedAtMixin,
    JsonType,
    UUIDPrimaryKeyMixin,
    utcnow,
)


class CostRecord(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "cost_records"
    __table_args__ = (
        UniqueConstraint("org_id", "row_hash", name="uq_cost_records_org_row_hash"),
        CheckConstraint(
            "data_source IN ('synthetic_demo', 'csv_import', 'live_aws', 'live_azure', 'live_gcp')",
            name="ck_cost_data_source",
        ),
        CheckConstraint("provider IN ('aws', 'azure', 'gcp')", name="ck_cost_provider"),
        Index("ix_cost_records_org_demo_date", "org_id", "is_demo", "usage_date"),
        Index(
            "ix_cost_records_org_demo_prov_svc_date",
            "org_id",
            "is_demo",
            "provider",
            "service_name",
            "usage_date",
        ),
        Index(
            "ix_cost_records_org_alloc_date", "org_id", "team_id", "project_id", "usage_date"
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    cloud_account_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True
    )
    import_job_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("billing_import_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    team_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    billing_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    service_name: Mapped[str] = mapped_column(String(120), nullable=False)
    service_category: Mapped[str] = mapped_column(String(48), default="other", nullable=False)
    region: Mapped[str] = mapped_column(String(64), default="global", nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    usage_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    charge_category: Mapped[str] = mapped_column(String(24), default="usage", nullable=False)
    usage_quantity: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    usage_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    billed_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    effective_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    tags_json: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    data_source: Mapped[str] = mapped_column(String(24), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ResourceInventory(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "resource_inventory"
    __table_args__ = (
        UniqueConstraint(
            "org_id",
            "cloud_account_id",
            "resource_id",
            "is_demo",
            name="uq_resource_inventory_identity",
        ),
        Index("ix_resource_inventory_org_type_state", "org_id", "resource_type", "state"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    cloud_account_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cloud_accounts.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(255), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    instance_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    state: Mapped[str] = mapped_column(String(40), nullable=False)
    size_gb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attached_resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    detached_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    data_source: Mapped[str] = mapped_column(String(24), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ResourceMetric(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "resource_metrics"
    __table_args__ = (
        UniqueConstraint(
            "org_id",
            "resource_inventory_id",
            "metric_date",
            name="uq_resource_metrics_daily",
        ),
        Index("ix_resource_metrics_org_date", "org_id", "metric_date"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    resource_inventory_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resource_inventory.id", ondelete="CASCADE"),
        nullable=False,
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    cpu_avg_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    cpu_p95_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    cpu_max_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    memory_avg_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    network_in_mb: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    network_out_mb: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    data_source: Mapped[str] = mapped_column(String(24), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
