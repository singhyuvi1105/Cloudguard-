from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    CreatedAtMixin,
    JsonType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utcnow,
)


class Budget(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("monthly_limit > 0", name="ck_budget_positive_limit"),
        CheckConstraint(
            "scope_type IN ('org', 'provider', 'account', 'service', 'team', 'project')",
            name="ck_budget_scope_type",
        ),
        Index("ix_budgets_org_demo_active", "org_id", "is_demo", "is_active"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), default="org", nullable=False)
    scope_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    monthly_limit: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    thresholds_pct: Mapped[list[int]] = mapped_column(
        JsonType, default=lambda: [50, 75, 90, 100], nullable=False
    )
    forecast_alert_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class BudgetAlert(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "budget_alerts"
    __table_args__ = (
        UniqueConstraint(
            "budget_id",
            "billing_month",
            "threshold_pct",
            "alert_type",
            name="uq_budget_alert_dedup",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    budget_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("budgets.id", ondelete="CASCADE"), nullable=False
    )
    billing_month: Mapped[date] = mapped_column(Date, nullable=False)
    threshold_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    alert_type: Mapped[str] = mapped_column(String(24), default="threshold", nullable=False)
    actual_spend: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    utilization_pct: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Notification(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('info', 'warning', 'high', 'critical')",
            name="ck_notification_severity",
        ),
        Index("ix_notifications_inbox", "org_id", "user_id", "is_read", "created_at"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="info", nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    link_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Report(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("format IN ('pdf', 'csv')", name="ck_report_format"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed')",
            name="ck_report_status",
        ),
        Index("ix_reports_org_created", "org_id", "created_at"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    filters_json: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    dataset_scope: Mapped[str] = mapped_column(String(16), default="real", nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SimulationScenario(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "simulation_scenarios"
    __table_args__ = (Index("ix_simulations_org_created", "org_id", "created_at"),)

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    dataset_scope: Mapped[str] = mapped_column(String(16), default="demo", nullable=False)
    baseline_period_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(
        JsonType, default=dict, nullable=False
    )
    result_summary_json: Mapped[dict[str, Any]] = mapped_column(
        JsonType, default=dict, nullable=False
    )
