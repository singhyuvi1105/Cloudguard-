from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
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
)


class MLModelRun(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "ml_model_runs"
    __table_args__ = (
        CheckConstraint("model_task IN ('forecast', 'anomaly')", name="ck_ml_task"),
        CheckConstraint(
            "data_source_scope IN ('real', 'demo')", name="ck_ml_data_source_scope"
        ),
        CheckConstraint(
            "status IN ('running', 'completed', 'failed', 'insufficient_data')",
            name="ck_ml_status",
        ),
        Index(
            "ix_ml_model_runs_lookup",
            "org_id",
            "model_task",
            "target_scope",
            "target_key",
            "is_active",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    model_task: Mapped[str] = mapped_column(String(24), nullable=False)
    target_scope: Mapped[str] = mapped_column(String(40), nullable=False)
    target_key: Mapped[str] = mapped_column(String(120), nullable=False)
    horizon_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    algorithm: Mapped[str] = mapped_column(String(60), nullable=False)
    data_source_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    train_start: Mapped[date] = mapped_column(Date, nullable=False)
    train_end: Mapped[date] = mapped_column(Date, nullable=False)
    test_start: Mapped[date] = mapped_column(Date, nullable=False)
    test_end: Mapped[date] = mapped_column(Date, nullable=False)
    n_train_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mae: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    rmse: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    smape: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    wape: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    baseline_wape: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    beats_baseline: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    coverage_80_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    params_json: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)
    features_json: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)
    artifact_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class Anomaly(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "anomalies"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')", name="ck_anomaly_severity"
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'false_positive')",
            name="ck_anomaly_status",
        ),
        Index(
            "ix_anomalies_org_filter",
            "org_id",
            "is_demo",
            "severity",
            "status",
            "detected_date",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    ml_run_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ml_model_runs.id", ondelete="SET NULL"), nullable=True
    )
    detected_date: Mapped[date] = mapped_column(Date, nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    service_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cloud_account_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True
    )
    actual_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    expected_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    variance_amount: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    variance_pct: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    anomaly_score: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    driver_type: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation_json: Mapped[dict[str, Any]] = mapped_column(
        JsonType, default=dict, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Forecast(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "forecasts"
    __table_args__ = (
        UniqueConstraint("ml_run_id", "forecast_date", name="uq_forecasts_run_date"),
        CheckConstraint("horizon_days IN (7, 30, 90)", name="ck_forecast_horizon"),
        Index(
            "ix_forecasts_lookup",
            "org_id",
            "is_demo",
            "horizon_days",
            "target_scope",
            "target_key",
            "forecast_date",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    ml_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("ml_model_runs.id", ondelete="CASCADE"), nullable=False
    )
    target_scope: Mapped[str] = mapped_column(String(40), nullable=False)
    target_key: Mapped[str] = mapped_column(String(120), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    lower_80: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    upper_80: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    lower_95: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    upper_95: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Recommendation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "recommendations"
    __table_args__ = (
        UniqueConstraint(
            "org_id", "fingerprint", "is_demo", name="uq_recommendations_fingerprint"
        ),
        CheckConstraint(
            "evidence_level IN ('metric_verified', 'billing_only')",
            name="ck_rec_evidence_level",
        ),
        CheckConstraint(
            "status IN ('open', 'in_review', 'accepted', 'dismissed', 'implemented_manual')",
            name="ck_rec_status",
        ),
        Index(
            "ix_recommendations_org_sort",
            "org_id",
            "is_demo",
            "status",
            "estimated_monthly_savings",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    cloud_account_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True
    )
    resource_inventory_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resource_inventory.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    service_name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str] = mapped_column(String(64), default="global", nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_level: Mapped[str] = mapped_column(String(24), nullable=False)
    estimated_monthly_savings: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    explanation_json: Mapped[dict[str, Any]] = mapped_column(
        JsonType, default=dict, nullable=False
    )
    manual_steps_json: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SavingsLedger(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "savings_ledger"
    __table_args__ = (
        CheckConstraint("stage IN ('accepted', 'realized')", name="ck_savings_stage"),
        Index("ix_savings_ledger_org_date", "org_id", "effective_date"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    recommendation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("recommendations.id", ondelete="CASCADE"), nullable=False
    )
    recorded_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    stage: Mapped[str] = mapped_column(String(24), nullable=False)
    monthly_amount: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
