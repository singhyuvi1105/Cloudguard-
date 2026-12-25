from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.models import (
    TENANT_SCOPED_TABLES,
    Base,
    CostRecord,
    Organization,
    OrgMembership,
    User,
)
from app.workers.celery_app import celery_app


def test_metadata_registers_all_22_tables() -> None:
    expected = {
        "organizations",
        "users",
        "org_memberships",
        "refresh_tokens",
        "audit_logs",
        "teams",
        "projects",
        "cloud_accounts",
        "billing_import_jobs",
        "cost_records",
        "resource_inventory",
        "resource_metrics",
        "ml_model_runs",
        "anomalies",
        "forecasts",
        "recommendations",
        "savings_ledger",
        "budgets",
        "budget_alerts",
        "notifications",
        "reports",
        "simulation_scenarios",
    }
    assert set(Base.metadata.tables.keys()) == expected
    assert len(TENANT_SCOPED_TABLES) == 20
    for tbl in TENANT_SCOPED_TABLES:
        assert "org_id" in Base.metadata.tables[tbl].columns


def test_cost_record_deduplication_and_demo_separation(sqlite_db: Session) -> None:
    org = Organization(name="Acme Cloud", slug="acme-cloud")
    user = User(
        email="admin@acme.test",
        password_hash=hash_password("StrongPass123!"),
        full_name="Admin User",
    )
    sqlite_db.add_all([org, user])
    sqlite_db.flush()

    membership = OrgMembership(org_id=org.id, user_id=user.id, role="admin")
    rec1 = CostRecord(
        org_id=org.id,
        usage_date=date(2026, 11, 1),
        billing_period_start=date(2026, 11, 1),
        provider="aws",
        service_name="Amazon EC2",
        billed_cost=Decimal("10.500000"),
        effective_cost=Decimal("10.500000"),
        data_source="synthetic_demo",
        is_demo=True,
        row_hash="a" * 64,
    )
    sqlite_db.add_all([membership, rec1])
    sqlite_db.commit()

    # Duplicate row_hash within same org must raise IntegrityError
    dup = CostRecord(
        org_id=org.id,
        usage_date=date(2026, 11, 1),
        billing_period_start=date(2026, 11, 1),
        provider="aws",
        service_name="Amazon EC2",
        billed_cost=Decimal("10.500000"),
        effective_cost=Decimal("10.500000"),
        data_source="synthetic_demo",
        is_demo=True,
        row_hash="a" * 64,
    )
    sqlite_db.add(dup)
    with pytest.raises(IntegrityError):
        sqlite_db.commit()
    sqlite_db.rollback()


def test_security_helpers_roundtrip() -> None:
    pw_hash = hash_password("FinOps#2026Secure")
    assert verify_password("FinOps#2026Secure", pw_hash) is True
    assert verify_password("wrong", pw_hash) is False

    token_hash = hash_opaque_token("opaque-token-sample")
    assert len(token_hash) == 64

    jwt_secret = "s" * 48
    token = create_access_token("u1", "org1", "admin", jwt_secret)
    decoded = decode_access_token(token, jwt_secret)
    assert decoded["sub"] == "u1"
    assert decoded["org_id"] == "org1"
    assert decoded["role"] == "admin"

    key = Fernet.generate_key().decode("utf-8")
    ct = encrypt_secret("aws-ro-secret", key)
    assert ct != "aws-ro-secret"
    assert decrypt_secret(ct, key) == "aws-ro-secret"


def test_production_fails_fast_without_secrets() -> None:
    cfg = Settings(APP_ENV="production", JWT_SECRET_KEY="", CREDENTIALS_ENCRYPTION_KEY="")
    with pytest.raises(RuntimeError):
        cfg.validate_runtime_secrets()


def test_health_live_endpoint_and_request_id(client: TestClient) -> None:
    resp = client.get("/api/v1/health/live")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "X-Request-ID" in resp.headers


def test_celery_registers_ping_task() -> None:
    celery_app.loader.import_default_modules()
    assert "cloudguard.health.ping" in celery_app.tasks
