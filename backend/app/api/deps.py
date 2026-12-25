from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, set_tenant_rls_context
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models import Organization, OrgMembership, User
from app.services.auth_service import _effective_jwt_secret


@dataclass(frozen=True)
class CurrentContext:
    user: User
    org: Organization
    membership: OrgMembership
    role: str


def get_current_context(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> CurrentContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("Missing bearer access token.")

    token = authorization.split(" ", 1)[1].strip()
    settings = get_settings()
    try:
        payload = decode_access_token(token, _effective_jwt_secret(), settings.JWT_ALGORITHM)
        user_id = UUID(str(payload["sub"]))
        org_id = UUID(str(payload["org_id"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired access token.") from exc

    set_tenant_rls_context(db, org_id)

    user = db.get(User, user_id)
    org = db.get(Organization, org_id)
    membership = db.scalar(
        select(OrgMembership).where(
            OrgMembership.user_id == user_id,
            OrgMembership.org_id == org_id,
            OrgMembership.status == "active",
        )
    )
    if user is None or not user.is_active or org is None or membership is None:
        raise UnauthorizedError("Session is no longer active.")

    return CurrentContext(user=user, org=org, membership=membership, role=membership.role)


def require_roles(*allowed_roles: str) -> Callable[[CurrentContext], CurrentContext]:
    def _dependency(ctx: CurrentContext = Depends(get_current_context)) -> CurrentContext:
        if ctx.role not in allowed_roles:
            raise ForbiddenError(
                f"Role '{ctx.role}' is not permitted to perform this action."
            )
        return ctx

    return _dependency
