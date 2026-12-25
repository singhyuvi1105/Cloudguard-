from __future__ import annotations

from collections.abc import Generator
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.models import Base
from app.providers.aws_adapter import AWSReadOnlyAdapter
from app.providers.azure_adapter import AzurePlannedAdapter
from app.providers.gcp_adapter import GCPPlannedAdapter
from app.services.report_service import sanitize_csv_cell


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase11_12.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def _signup_hdr(client: TestClient, email: str, org_name: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Admin",
            "org_name": org_name,
            "email": email,
            "password": "StrongPass#2026",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_aws_readonly_adapter_mocked_and_planned_stubs() -> None:
    fake_session = MagicMock()
    sts_client = MagicMock()
    sts_client.get_caller_identity.return_value = {
        "Account": "123456789012",
        "Arn": "arn:aws:sts::123456789012:assumed-role/cloudguard-ro/sess",
    }
    cw_client = MagicMock()
    cw_client.list_metrics.return_value = {"Metrics": []}
    ce_client = MagicMock()
    ce_client.get_dimension_values.return_value = {"DimensionValues": []}
    ce_client.get_cost_and_usage.return_value = {
        "ResultsByTime": [
            {
                "TimePeriod": {"Start": "2026-11-01"},
                "Groups": [
                    {
                        "Keys": ["Amazon EC2", "us-east-1"],
                        "Metrics": {
                            "UnblendedCost": {"Amount": "42.50", "Unit": "USD"},
                            "NetUnblendedCost": {"Amount": "38.00", "Unit": "USD"},
                        },
                    }
                ],
            }
        ]
    }
    fake_session.client.side_effect = lambda svc, **_: {
        "sts": sts_client,
        "cloudwatch": cw_client,
        "ce": ce_client,
    }[svc]

    adapter = AWSReadOnlyAdapter(session_factory=lambda: fake_session)
    ver = adapter.verify_connection()
    assert ver.ok is True
    assert ver.read_only_verified is True
    assert ver.has_telemetry_access is True

    costs = adapter.fetch_daily_costs(date(2026, 11, 1), date(2026, 11, 2))
    assert len(costs) == 1
    assert float(costs[0].billed_cost) == pytest.approx(42.50)

    # Azure / GCP explicitly planned
    assert AzurePlannedAdapter().verify_connection().ok is False
    assert GCPPlannedAdapter().verify_connection().ok is False


def test_cloud_account_api_redacts_secrets_and_blocks_planned(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "aws@acme.example.com", "AWS Org")

    # Azure & GCP return structured 501
    az = api_client.post(
        "/api/v1/cloud-accounts",
        json={
            "provider": "azure",
            "display_name": "My Azure",
            "external_account_id": "sub-1234",
        },
        headers=hdr,
    )
    assert az.status_code == 501

    created = api_client.post(
        "/api/v1/cloud-accounts",
        json={
            "provider": "aws",
            "display_name": "Prod AWS RO",
            "external_account_id": "123456789012",
            "auth_mode": "iam_role_sts",
            "iam_role_arn": "arn:aws:iam::123456789012:role/CloudGuardReadOnly",
        },
        headers=hdr,
    )
    assert created.status_code == 201
    body = created.json()
    assert "external_id_enc" not in body
    assert "credentials_enc" not in body


def test_budgets_dedup_alerts_notifications_and_reports(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "gov@acme.example.com", "Gov Org")
    other_hdr = _signup_hdr(api_client, "other@gov.example.com", "Other Gov")
    assert api_client.post("/api/v1/demo/seed", headers=hdr).status_code == 201

    # Create a tiny budget so current MTD spend triggers ALL 4 thresholds (50/75/90/100)
    b = api_client.post(
        "/api/v1/budgets",
        json={"name": "Tight Demo Cap", "monthly_limit": 100.0, "dataset_scope": "demo"},
        headers=hdr,
    )
    assert b.status_code == 201
    bid = b.json()["id"]
    assert b.json()["utilization_pct"] > 100.0

    alerts = api_client.get(f"/api/v1/budgets/{bid}/alerts", headers=hdr).json()
    assert {a["threshold_pct"] for a in alerts} == {50, 75, 90, 100}

    # Re-evaluating fires ZERO duplicate alerts
    ev2 = api_client.post("/api/v1/budgets/evaluate?dataset_scope=demo", headers=hdr).json()
    assert ev2["new_alerts_triggered"] == 0

    notifs = api_client.get("/api/v1/notifications?unread_only=true", headers=hdr).json()
    assert len(notifs) == 4
    marked = api_client.post("/api/v1/notifications/read-all", headers=hdr).json()
    assert marked["marked_read"] == 4

    # CSV formula injection neutralization
    assert sanitize_csv_cell("=CMD|calc") == "'=CMD|calc"
    assert sanitize_csv_cell("+1+1") == "'+1+1"

    # Generate PDF (ReportLab) & CSV reports and download
    pdf_rep = api_client.post(
        "/api/v1/reports",
        json={"report_type": "monthly_summary", "format": "pdf", "dataset_scope": "demo"},
        headers=hdr,
    )
    assert pdf_rep.status_code == 201
    rid = pdf_rep.json()["id"]
    dl = api_client.get(f"/api/v1/reports/{rid}/download", headers=hdr)
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF")

    # Cross-tenant cannot download report
    assert api_client.get(f"/api/v1/reports/{rid}/download", headers=other_hdr).status_code == 404

    csv_rep = api_client.post(
        "/api/v1/reports",
        json={"report_type": "cost_export_csv", "format": "csv", "dataset_scope": "demo"},
        headers=hdr,
    )
    assert csv_rep.status_code == 201
    csv_dl = api_client.get(f"/api/v1/reports/{csv_rep.json()['id']}/download", headers=hdr)
    assert csv_dl.status_code == 200
    assert b"usage_date,provider,service_name" in csv_dl.content
