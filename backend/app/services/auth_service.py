from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import set_auth_lookup_context, set_tenant_rls_context
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.models import Organization, OrgMembership, RefreshToken, User
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    MeResponse,
    OrgSummary,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserSummary,
)
from app.services.audit_service import record_audit_event


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base[:64]}-{secrets.token_hex(3)}"


def _effective_jwt_secret() -> str:
    settings = get_settings()
    if settings.JWT_SECRET_KEY:
        return settings.JWT_SECRET_KEY
    if settings.APP_ENV in ("development", "test"):
        # Dev-only ephemeral key generated per process when .env isn't configured yet.
        return _DEV_EPHEMERAL_SECRET
    raise RuntimeError("JWT_SECRET_KEY must be set in non-development environments.")


_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def build_me_response(user: User, org: Organization, role: str) -> MeResponse:
    return MeResponse(
        user=UserSummary.model_validate(user),
        organization=OrgSummary(
            id=org.id,
            name=org.name,
            slug=org.slug,
            default_currency=org.default_currency,
            fiscal_month_start=org.fiscal_month_start,
            anomaly_min_impact=float(org.anomaly_min_impact),
            default_dataset_scope=org.default_dataset_scope,
        ),
        role=role,  # type: ignore[arg-type]
    )


def _issue_tokens(
    db: Session,
    *,
    user: User,
    org: Organization,
    role: str,
    family_id: UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[AuthTokenResponse, str]:
    settings = get_settings()
    access_token = create_access_token(
        subject=str(user.id),
        org_id=str(org.id),
        role=role,
        secret_key=_effective_jwt_secret(),
        algorithm=settings.JWT_ALGORITHM,
        expires_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
    )
    raw_refresh = generate_opaque_token(32)
    refresh_row = RefreshToken(
        user_id=user.id,
        org_id=org.id,
        token_hash=hash_opaque_token(raw_refresh),
        family_id=family_id or uuid4(),
        expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=ip_address,
    )
    db.add(refresh_row)
    response = AuthTokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        me=build_me_response(user, org, role),
    )
    return response, raw_refresh


def signup_user(
    db: Session,
    payload: SignupRequest,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[AuthTokenResponse, str]:
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if existing is not None:
        raise ConflictError("An account with this email already exists.")

    org = Organization(name=payload.org_name.strip(), slug=_slugify(payload.org_name))
    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        last_login_at=datetime.now(UTC),
    )
    db.add_all([org, user])
    db.flush()

    set_tenant_rls_context(db, org.id)

    membership = OrgMembership(org_id=org.id, user_id=user.id, role="admin", status="active")
    db.add(membership)
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="auth.signup",
        entity_type="user",
        entity_id=user.id,
        metadata={"org_slug": org.slug, "role": "admin"},
        ip_address=ip_address,
    )
    token_resp, raw_refresh = _issue_tokens(
        db,
        user=user,
        org=org,
        role="admin",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return token_resp, raw_refresh


def login_user(
    db: Session,
    payload: LoginRequest,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[AuthTokenResponse, str]:
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        raise UnauthorizedError("Invalid email or password.")

    set_auth_lookup_context(db, True)
    membership = db.scalar(
        select(OrgMembership)
        .where(OrgMembership.user_id == user.id, OrgMembership.status == "active")
        .order_by(OrgMembership.created_at.asc())
    )
    set_auth_lookup_context(db, False)
    if membership is None:
        raise UnauthorizedError("No active organization membership found.")

    org = db.get(Organization, membership.org_id)
    if org is None:
        raise UnauthorizedError("Organization not found.")

    set_tenant_rls_context(db, org.id)
    user.last_login_at = datetime.now(UTC)

    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        ip_address=ip_address,
    )
    token_resp, raw_refresh = _issue_tokens(
        db,
        user=user,
        org=org,
        role=membership.role,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return token_resp, raw_refresh


def rotate_refresh_token(
    db: Session,
    raw_refresh_token: str | None,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[AuthTokenResponse, str]:
    if not raw_refresh_token:
        raise UnauthorizedError("Refresh token missing.")

    token_hash = hash_opaque_token(raw_refresh_token)
    set_auth_lookup_context(db, True)
    existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if existing is None:
        set_auth_lookup_context(db, False)
        raise UnauthorizedError("Invalid refresh token.")

    now = datetime.now(UTC)
    if existing.revoked_at is not None:
        # Reuse detected: revoke entire token family immediately.
        set_tenant_rls_context(db, existing.org_id)
        set_auth_lookup_context(db, False)
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == existing.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise UnauthorizedError("Refresh token reuse detected. Please sign in again.")

    if _as_utc(existing.expires_at) <= now:
        set_tenant_rls_context(db, existing.org_id)
        set_auth_lookup_context(db, False)
        existing.revoked_at = now
        db.commit()
        raise UnauthorizedError("Refresh token expired.")

    set_tenant_rls_context(db, existing.org_id)
    set_auth_lookup_context(db, False)
    user = db.get(User, existing.user_id)
    org = db.get(Organization, existing.org_id)
    membership = db.scalar(
        select(OrgMembership).where(
            OrgMembership.org_id == existing.org_id,
            OrgMembership.user_id == existing.user_id,
            OrgMembership.status == "active",
        )
    )
    if user is None or not user.is_active or org is None or membership is None:
        existing.revoked_at = now
        db.commit()
        raise UnauthorizedError("Account or membership is no longer active.")

    existing.revoked_at = now
    token_resp, new_raw = _issue_tokens(
        db,
        user=user,
        org=org,
        role=membership.role,
        family_id=existing.family_id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    return token_resp, new_raw


def logout_user(
    db: Session,
    raw_refresh_token: str | None,
    *,
    ip_address: str | None = None,
) -> None:
    if not raw_refresh_token:
        return
    token_hash = hash_opaque_token(raw_refresh_token)
    set_auth_lookup_context(db, True)
    existing = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if existing is None:
        set_auth_lookup_context(db, False)
        return
    set_tenant_rls_context(db, existing.org_id)
    set_auth_lookup_context(db, False)
    now = datetime.now(UTC)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == existing.family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_event(
        db,
        org_id=existing.org_id,
        actor_user_id=existing.user_id,
        action="auth.logout",
        entity_type="user",
        entity_id=existing.user_id,
        ip_address=ip_address,
    )
    db.commit()


def update_profile(
    db: Session,
    user: User,
    org: Organization,
    role: str,
    payload: ProfileUpdateRequest,
) -> MeResponse:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.theme_preference is not None:
        user.theme_preference = payload.theme_preference
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="profile.updated",
        entity_type="user",
        entity_id=user.id,
    )
    db.commit()
    db.refresh(user)
    return build_me_response(user, org, role)


def change_password(
    db: Session,
    user: User,
    org: Organization,
    payload: PasswordChangeRequest,
    *,
    ip_address: str | None = None,
) -> None:
    if not verify_password(payload.current_password, user.password_hash):
        raise UnauthorizedError("Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(UTC)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="profile.password_changed",
        entity_type="user",
        entity_id=user.id,
        ip_address=ip_address,
    )
    db.commit()
