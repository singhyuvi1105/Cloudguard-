from __future__ import annotations

import json
import secrets
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentContext, get_current_context, require_roles
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.security import decrypt_secret, encrypt_secret
from app.models import CloudAccount
from app.providers.aws_adapter import AWSReadOnlyAdapter
from app.schemas.cloud_account import (
    CloudAccountCreateRequest,
    CloudAccountResponse,
    CloudAccountVerifyResponse,
)
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/cloud-accounts", tags=["Cloud Accounts (Read-Only)"])

_DEV_FALLBACK_FERNET = Fernet.generate_key().decode("utf-8")


def _fernet_key() -> str:
    cfg = get_settings()
    if cfg.CREDENTIALS_ENCRYPTION_KEY and "CHANGE_ME" not in cfg.CREDENTIALS_ENCRYPTION_KEY:
        return cfg.CREDENTIALS_ENCRYPTION_KEY
    if cfg.APP_ENV in ("development", "test"):
        return _DEV_FALLBACK_FERNET
    raise RuntimeError("CREDENTIALS_ENCRYPTION_KEY must be configured.")


def _to_dto(row: CloudAccount) -> CloudAccountResponse:
    return CloudAccountResponse(
        id=row.id,
        provider=row.provider,
        display_name=row.display_name,
        external_account_id=row.external_account_id,
        auth_mode=row.auth_mode,
        iam_role_arn=row.iam_role_arn,
        is_read_only_verified=row.is_read_only_verified,
        has_telemetry_access=row.has_telemetry_access,
        is_demo=row.is_demo,
        status=row.status,
        last_sync_at=row.last_sync_at,
        last_error=row.last_error,
        created_at=row.created_at,
    )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=list[CloudAccountResponse])
def list_cloud_accounts(
    ctx: CurrentContext = Depends(get_current_context),
    db: Session = Depends(get_db),
) -> list[CloudAccountResponse]:
    rows = db.scalars(
        select(CloudAccount)
        .where(CloudAccount.org_id == ctx.org.id)
        .order_by(CloudAccount.is_demo.asc(), CloudAccount.created_at.desc())
    ).all()
    return [_to_dto(r) for r in rows]


@router.post("", response_model=CloudAccountResponse, status_code=201)
def create_cloud_account(
    payload: CloudAccountCreateRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> CloudAccountResponse:
    if payload.provider in ("azure", "gcp"):
        raise AppError(
            "PROVIDER_ADAPTER_PLANNED",
            f"{payload.provider.upper()} live API adapter is planned. "
            "Upload billing CSV exports in the meantime.",
            status_code=501,
        )

    dup = db.scalar(
        select(CloudAccount).where(
            CloudAccount.org_id == ctx.org.id,
            CloudAccount.provider == payload.provider,
            CloudAccount.external_account_id == payload.external_account_id.strip(),
        )
    )
    if dup is not None:
        raise ConflictError("Cloud account ID is already connected for this organization.")

    key = _fernet_key()
    ext_id_enc: str | None = None
    creds_enc: str | None = None

    if payload.auth_mode == "iam_role_sts":
        if not payload.iam_role_arn or not payload.iam_role_arn.startswith("arn:aws:iam::"):
            raise AppError(
                "INVALID_ROLE_ARN",
                "STS mode requires a valid IAM Role ARN (arn:aws:iam::...).",
                status_code=400,
            )
        ext_id = f"{get_settings().AWS_EXTERNAL_ID_PREFIX}{secrets.token_urlsafe(18)}"
        ext_id_enc = encrypt_secret(ext_id, key)
    else:
        if not payload.access_key_id or not payload.secret_access_key:
            raise AppError(
                "MISSING_KEYS",
                "Read-only access_key_id and secret_access_key are required.",
                status_code=400,
            )
        creds_enc = encrypt_secret(
            json.dumps(
                {
                    "access_key_id": payload.access_key_id.strip(),
                    "secret_access_key": payload.secret_access_key.strip(),
                }
            ),
            key,
        )

    acct = CloudAccount(
        org_id=ctx.org.id,
        provider="aws",
        display_name=payload.display_name.strip(),
        external_account_id=payload.external_account_id.strip(),
        auth_mode=payload.auth_mode,
        iam_role_arn=payload.iam_role_arn.strip() if payload.iam_role_arn else None,
        external_id_enc=ext_id_enc,
        credentials_enc=creds_enc,
        is_demo=False,
        status="pending",
    )
    db.add(acct)
    db.flush()
    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="cloud_account.created",
        entity_type="cloud_account",
        entity_id=acct.id,
        metadata={"provider": "aws", "auth_mode": payload.auth_mode},
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(acct)
    return _to_dto(acct)


@router.post("/{account_id}/verify", response_model=CloudAccountVerifyResponse)
def verify_cloud_account(
    account_id: UUID,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> CloudAccountVerifyResponse:
    acct = db.scalar(
        select(CloudAccount).where(
            CloudAccount.id == account_id, CloudAccount.org_id == ctx.org.id
        )
    )
    if acct is None:
        raise NotFoundError("Cloud account not found.")
    if acct.is_demo:
        return CloudAccountVerifyResponse(
            account_id=acct.id,
            ok=True,
            read_only_verified=True,
            has_telemetry_access=True,
            details={"mode": "synthetic_demo"},
        )

    key = _fernet_key()
    ext_id = decrypt_secret(acct.external_id_enc, key) if acct.external_id_enc else None
    ak = sk = None
    if acct.credentials_enc:
        data = json.loads(decrypt_secret(acct.credentials_enc, key))
        ak, sk = data.get("access_key_id"), data.get("secret_access_key")

    adapter = AWSReadOnlyAdapter(
        region=get_settings().AWS_DEFAULT_REGION,
        role_arn=acct.iam_role_arn,
        external_id=ext_id,
        access_key_id=ak,
        secret_access_key=sk,
    )
    res = adapter.verify_connection()
    acct.is_read_only_verified = res.read_only_verified
    acct.has_telemetry_access = res.has_telemetry_access
    acct.status = "active" if res.ok else "error"
    acct.last_error = res.error_message
    db.commit()

    return CloudAccountVerifyResponse(
        account_id=acct.id,
        ok=res.ok,
        read_only_verified=res.read_only_verified,
        has_telemetry_access=res.has_telemetry_access,
        details=res.details,
        error_message=res.error_message,
    )


@router.delete("/{account_id}")
def delete_cloud_account(
    account_id: UUID,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    acct = db.scalar(
        select(CloudAccount).where(
            CloudAccount.id == account_id, CloudAccount.org_id == ctx.org.id
        )
    )
    if acct is None:
        raise NotFoundError("Cloud account not found.")
    db.delete(acct)
    record_audit_event(
        db,
        org_id=ctx.org.id,
        actor_user_id=ctx.user.id,
        action="cloud_account.deleted",
        entity_type="cloud_account",
        entity_id=account_id,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"status": "deleted"}
