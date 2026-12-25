from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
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


class Team(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_teams_org_name"),)

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    cost_center_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lead_email: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Project(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("org_id", "name", name="uq_projects_org_name"),
        CheckConstraint(
            "environment IN ('prod', 'staging', 'dev', 'shared')",
            name="ck_project_environment",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    environment: Mapped[str] = mapped_column(String(24), default="prod", nullable=False)
    tag_match_json: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict, nullable=False)


class CloudAccount(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "cloud_accounts"
    __table_args__ = (
        UniqueConstraint(
            "org_id", "provider", "external_account_id", name="uq_cloud_account_ext"
        ),
        CheckConstraint("provider IN ('aws', 'azure', 'gcp')", name="ck_cloud_provider"),
        CheckConstraint(
            "auth_mode IN ('iam_role_sts', 'access_key_ro', 'csv_only', 'synthetic_demo')",
            name="ck_cloud_auth_mode",
        ),
        CheckConstraint(
            "status IN ('active', 'pending', 'error', 'disabled', 'planned')",
            name="ck_cloud_status",
        ),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    external_account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    auth_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    iam_role_arn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_id_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    credentials_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_read_only_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_telemetry_access: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class BillingImportJob(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "billing_import_jobs"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('csv_import', 'aws_sync', 'synthetic_demo')",
            name="ck_import_source_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed', 'partial')",
            name="ck_import_status",
        ),
        Index("ix_billing_import_jobs_org_created", "org_id", "created_at"),
        Index("ix_billing_import_jobs_org_sha256", "org_id", "file_sha256"),
    )

    org_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    cloud_account_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cloud_accounts.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    inserted_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_duplicates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_summary_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JsonType, default=list, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
