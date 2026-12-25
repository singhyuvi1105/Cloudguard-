from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ProviderLiteral = Literal["aws", "azure", "gcp"]
AuthModeLiteral = Literal["iam_role_sts", "access_key_ro"]


class CloudAccountCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderLiteral = "aws"
    display_name: str = Field(min_length=2, max_length=120)
    external_account_id: str = Field(min_length=4, max_length=64)
    auth_mode: AuthModeLiteral = "iam_role_sts"
    iam_role_arn: str | None = Field(default=None, max_length=255)
    access_key_id: str | None = Field(default=None, max_length=128)
    secret_access_key: str | None = Field(default=None, max_length=256)


class CloudAccountResponse(BaseModel):
    """Never exposes credentials_enc or external_id_enc."""

    id: UUID
    provider: str
    display_name: str
    external_account_id: str
    auth_mode: str
    iam_role_arn: str | None
    is_read_only_verified: bool
    has_telemetry_access: bool
    is_demo: bool
    status: str
    last_sync_at: datetime | None
    last_error: str | None
    created_at: datetime


class CloudAccountVerifyResponse(BaseModel):
    account_id: UUID
    ok: bool
    read_only_verified: bool
    has_telemetry_access: bool
    details: dict[str, Any]
    error_message: str | None = None
