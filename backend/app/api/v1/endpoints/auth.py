from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context
from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    MeResponse,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    SignupRequest,
)
from app.services.auth_service import (
    build_me_response,
    change_password,
    login_user,
    logout_user,
    rotate_refresh_token,
    signup_user,
    update_profile,
)

router = APIRouter(tags=["Authentication & Profile"])

REFRESH_COOKIE_NAME = "cg_refresh_token"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path=f"{settings.API_V1_PREFIX}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=f"{settings.API_V1_PREFIX}/auth",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/auth/signup", response_model=AuthTokenResponse, status_code=201)
def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    token_resp, raw_refresh = signup_user(
        db,
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, raw_refresh)
    return token_resp


@router.post("/auth/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    token_resp, raw_refresh = login_user(
        db,
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, raw_refresh)
    return token_resp


@router.post("/auth/refresh", response_model=AuthTokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    cg_refresh_token: str | None = Cookie(default=None),
) -> AuthTokenResponse:
    token_resp, new_raw = rotate_refresh_token(
        db,
        cg_refresh_token,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, new_raw)
    return token_resp


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    cg_refresh_token: str | None = Cookie(default=None),
) -> dict[str, str]:
    logout_user(db, cg_refresh_token, ip_address=_client_ip(request))
    _clear_refresh_cookie(response)
    return {"status": "logged_out"}


@router.get("/auth/me", response_model=MeResponse)
def me(ctx: CurrentContext = Depends(get_current_context)) -> MeResponse:
    return build_me_response(ctx.user, ctx.org, ctx.role)


@router.patch("/profile", response_model=MeResponse)
def patch_profile(
    payload: ProfileUpdateRequest,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> MeResponse:
    return update_profile(db, ctx.user, ctx.org, ctx.role, payload)


@router.post("/profile/change-password")
def post_change_password(
    payload: PasswordChangeRequest,
    request: Request,
    response: Response,
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    change_password(db, ctx.user, ctx.org, payload, ip_address=_client_ip(request))
    _clear_refresh_cookie(response)
    return {"status": "password_updated"}
