from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.auth import RoleLiteral

MemberStatusLiteral = Literal["active", "invited", "disabled"]
EnvironmentLiteral = Literal["prod", "staging", "dev", "shared"]


class OrgUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)
    fiscal_month_start: int | None = Field(default=None, ge=1, le=28)
    anomaly_min_impact: float | None = Field(default=None, ge=0, le=100000)
    default_dataset_scope: Literal["real", "demo"] | None = None


class MemberCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    role: RoleLiteral
    temporary_password: str = Field(min_length=8, max_length=128)


class MemberUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: RoleLiteral | None = None
    status: MemberStatusLiteral | None = None


class MemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    email: EmailStr
    full_name: str
    role: RoleLiteral
    status: MemberStatusLiteral
    created_at: datetime


class TeamCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    cost_center_code: str | None = Field(default=None, max_length=40)
    lead_email: EmailStr | None = None


class TeamUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=100)
    cost_center_code: str | None = Field(default=None, max_length=40)
    lead_email: EmailStr | None = None


class TeamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    cost_center_code: str | None
    lead_email: str | None
    created_at: datetime


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    team_id: UUID | None = None
    environment: EnvironmentLiteral = "prod"
    tag_match_json: dict[str, str] = Field(default_factory=dict)


class ProjectUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    team_id: UUID | None = None
    environment: EnvironmentLiteral | None = None
    tag_match_json: dict[str, str] | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    team_id: UUID | None
    name: str
    environment: EnvironmentLiteral
    tag_match_json: dict[str, Any]
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_user_id: UUID | None
    action: str
    entity_type: str
    entity_id: UUID | None
    metadata_json: dict[str, Any]
    ip_address: str | None
    request_id: str | None
    created_at: datetime
