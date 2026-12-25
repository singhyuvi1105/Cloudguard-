from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_password
from app.models import AuditLog, OrgMembership, Project, Team, User
from app.schemas.auth import OrgSummary
from app.schemas.org import (
    AuditLogResponse,
    MemberCreateRequest,
    MemberResponse,
    MemberUpdateRequest,
    OrgUpdateRequest,
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
    TeamCreateRequest,
    TeamResponse,
    TeamUpdateRequest,
)
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["Organization, RBAC & Allocation"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _active_admin_count(db: Session, org_id: UUID) -> int:
    count = db.scalar(
        select(func.count(OrgMembership.id)).where(
            OrgMembership.org_id == org_id,
            OrgMembership.role == "admin",
            OrgMembership.status == "active",
        )
    )
    return int(count or 0)


def _org_to_summary(ctx: CurrentContext) -> OrgSummary:
    org = ctx.org
    return OrgSummary(
        id=org.id,
        name=org.name,
        slug=org.slug,
        default_currency=org.default_currency,
        fiscal_month_start=org.fiscal_month_start,
        anomaly_min_impact=float(org.anomaly_min_impact),
        default_dataset_scope=org.default_dataset_scope,
    )


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------
@router.get("/org", response_model=OrgSummary)
def get_org(ctx: CurrentContext = Depends(get_current_context)) -> OrgSummary:
    return _org_to_summary(ctx)


@router.patch("/org", response_model=OrgSummary)
def update_org(
    payload: OrgUpdateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> OrgSummary:
    org = ctx.org
    changes: dict[str, object] = {}
    if payload.name is not None:
        org.name = payload.name.strip()
        changes["name"] = org.name
    if payload.default_currency is not None:
        org.default_currency = payload.default_currency.upper()
        changes["default_currency"] = org.default_currency
    if payload.fiscal_month_start is not None:
        org.fiscal_month_start = payload.fiscal_month_start
        changes["fiscal_month_start"] = org.fiscal_month_start
    if payload.anomaly_min_impact is not None:
        org.anomaly_min_impact = Decimal(str(payload.anomaly_min_impact))
        changes["anomaly_min_impact"] = float(org.anomaly_min_impact)
    if payload.default_dataset_scope is not None:
        org.default_dataset_scope = payload.default_dataset_scope
        changes["default_dataset_scope"] = org.default_dataset_scope

    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=ctx.user.id,
        action="org.updated",
        entity_type="organization",
        entity_id=org.id,
        metadata=changes,
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(org)
    return _org_to_summary(ctx)


# ---------------------------------------------------------------------------
# Members & RBAC (Admin only)
# ---------------------------------------------------------------------------
@router.get("/org/members", response_model=list[MemberResponse])
def list_members(
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[MemberResponse]:
    rows = db.execute(
        select(OrgMembership, User)
        .join(User, User.id == OrgMembership.user_id)
        .where(OrgMembership.org_id == ctx.org.id)
        .order_by(OrgMembership.created_at.asc())
    ).all()
    return [
        MemberResponse(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,  # type: ignore[arg-type]
            status=m.status,  # type: ignore[arg-type]
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post("/org/members", response_model=MemberResponse, status_code=201)
def add_member(
    payload: MemberCreateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MemberResponse:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        user = User(
            email=email,
            password_hash=hash_password(payload.temporary_password),
            full_name=payload.full_name.strip(),
            is_active=True,
        )
        db.add(user)
        db.flush()

    existing_membership = db.scalar(
        select(OrgMembership).where(
            OrgMembership.org_id == ctx.org.id,
            OrgMembership.user_id == user.id,
        )
    )
    if existing_membership is not None:
        raise ConflictError("User is already a member of this organization.")

    membership = OrgMembership(
        org_id=ctx.org.id,
        user_id=user.id,
        role=payload.role,
        status="active",
        invited_by=ctx.user.id,
    )
    db.add(membership)
    db.flush()

    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="org.member_added",
        entity_type="org_membership",
        entity_id=membership.id,
        metadata={"email": email, "role": payload.role},
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(membership)

    return MemberResponse(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,  # type: ignore[arg-type]
        status=membership.status,  # type: ignore[arg-type]
        created_at=membership.created_at,
    )


@router.patch("/org/members/{member_id}", response_model=MemberResponse)
def update_member(
    member_id: UUID,
    payload: MemberUpdateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MemberResponse:
    membership = db.scalar(
        select(OrgMembership).where(
            OrgMembership.id == member_id, OrgMembership.org_id == ctx.org.id
        )
    )
    if membership is None:
        raise NotFoundError("Member not found in this organization.")

    demoting_admin = (
        membership.role == "admin"
        and membership.status == "active"
        and (
            (payload.role is not None and payload.role != "admin")
            or (payload.status is not None and payload.status != "active")
        )
    )
    if demoting_admin and _active_admin_count(db, ctx.org.id) <= 1:
        raise ConflictError("Cannot demote or disable the last active Admin.")

    if payload.role is not None:
        membership.role = payload.role
    if payload.status is not None:
        membership.status = payload.status

    user = db.get(User, membership.user_id)
    assert user is not None

    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="org.member_updated",
        entity_type="org_membership",
        entity_id=membership.id,
        metadata={"role": membership.role, "status": membership.status},
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(membership)

    return MemberResponse(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,  # type: ignore[arg-type]
        status=membership.status,  # type: ignore[arg-type]
        created_at=membership.created_at,
    )


@router.delete("/org/members/{member_id}")
def disable_member(
    member_id: UUID,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    membership = db.scalar(
        select(OrgMembership).where(
            OrgMembership.id == member_id, OrgMembership.org_id == ctx.org.id
        )
    )
    if membership is None:
        raise NotFoundError("Member not found in this organization.")

    if (
        membership.role == "admin"
        and membership.status == "active"
        and _active_admin_count(db, ctx.org.id) <= 1
    ):
        raise ConflictError("Cannot remove the last active Admin.")

    membership.status = "disabled"
    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="org.member_disabled",
        entity_type="org_membership",
        entity_id=membership.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"status": "disabled"}


# ---------------------------------------------------------------------------
# Teams & Projects Allocation
# ---------------------------------------------------------------------------
@router.get("/teams", response_model=list[TeamResponse])
def list_teams(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[TeamResponse]:
    teams = db.scalars(
        select(Team).where(Team.org_id == ctx.org.id).order_by(Team.name.asc())
    ).all()
    return [TeamResponse.model_validate(t) for t in teams]


@router.post("/teams", response_model=TeamResponse, status_code=201)
def create_team(
    payload: TeamCreateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> TeamResponse:
    exists = db.scalar(
        select(Team).where(
            Team.org_id == ctx.org.id,
            func.lower(Team.name) == payload.name.strip().lower(),
        )
    )
    if exists is not None:
        raise ConflictError("A team with this name already exists.")

    team = Team(
        org_id=ctx.org.id,
        name=payload.name.strip(),
        cost_center_code=payload.cost_center_code,
        lead_email=str(payload.lead_email) if payload.lead_email else None,
    )
    db.add(team)
    db.flush()
    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="team.created",
        entity_type="team",
        entity_id=team.id,
        metadata={"name": team.name},
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(team)
    return TeamResponse.model_validate(team)


@router.patch("/teams/{team_id}", response_model=TeamResponse)
def update_team(
    team_id: UUID,
    payload: TeamUpdateRequest,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> TeamResponse:
    team = db.scalar(select(Team).where(Team.id == team_id, Team.org_id == ctx.org.id))
    if team is None:
        raise NotFoundError("Team not found.")
    if payload.name is not None:
        team.name = payload.name.strip()
    if payload.cost_center_code is not None:
        team.cost_center_code = payload.cost_center_code
    if payload.lead_email is not None:
        team.lead_email = str(payload.lead_email)
    db.commit()
    db.refresh(team)
    return TeamResponse.model_validate(team)


@router.delete("/teams/{team_id}")
def delete_team(
    team_id: UUID,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    team = db.scalar(select(Team).where(Team.id == team_id, Team.org_id == ctx.org.id))
    if team is None:
        raise NotFoundError("Team not found.")
    db.delete(team)
    db.commit()
    return {"status": "deleted"}


@router.get("/projects", response_model=list[ProjectResponse])
def list_projects(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    projects = db.scalars(
        select(Project).where(Project.org_id == ctx.org.id).order_by(Project.name.asc())
    ).all()
    return [ProjectResponse.model_validate(p) for p in projects]


@router.post("/projects", response_model=ProjectResponse, status_code=201)
def create_project(
    payload: ProjectCreateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    if payload.team_id is not None:
        team = db.scalar(
            select(Team).where(Team.id == payload.team_id, Team.org_id == ctx.org.id)
        )
        if team is None:
            raise NotFoundError("Team not found in this organization.")

    exists = db.scalar(
        select(Project).where(
            Project.org_id == ctx.org.id,
            func.lower(Project.name) == payload.name.strip().lower(),
        )
    )
    if exists is not None:
        raise ConflictError("A project with this name already exists.")

    project = Project(
        org_id=ctx.org.id,
        team_id=payload.team_id,
        name=payload.name.strip(),
        environment=payload.environment,
        tag_match_json=payload.tag_match_json,
    )
    db.add(project)
    db.flush()
    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="project.created",
        entity_type="project",
        entity_id=project.id,
        metadata={"name": project.name, "environment": project.environment},
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.patch("/projects/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: UUID,
    payload: ProjectUpdateRequest,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.org_id == ctx.org.id)
    )
    if project is None:
        raise NotFoundError("Project not found.")
    if payload.team_id is not None:
        team = db.scalar(
            select(Team).where(Team.id == payload.team_id, Team.org_id == ctx.org.id)
        )
        if team is None:
            raise NotFoundError("Team not found in this organization.")
        project.team_id = payload.team_id
    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.environment is not None:
        project.environment = payload.environment
    if payload.tag_match_json is not None:
        project.tag_match_json = payload.tag_match_json
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: UUID,
    ctx: CurrentContext = Depends(require_roles("admin", "finance_manager")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.org_id == ctx.org.id)
    )
    if project is None:
        raise NotFoundError("Project not found.")
    db.delete(project)
    db.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Audit Logs (Admin only)
# ---------------------------------------------------------------------------
@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.org_id == ctx.org.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [AuditLogResponse.model_validate(entry) for entry in logs]
