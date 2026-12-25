from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.models import Base

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "sample_data"


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase10_opt.db"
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
            "full_name": "FinOps Lead",
            "org_name": org_name,
            "email": email,
            "password": "StrongPass#2026",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_metric_verified_recommendations_and_savings_funnel(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "opt@acme.example.com", "Opt Org")
    assert api_client.post("/api/v1/demo/seed", headers=hdr).status_code == 201

    an = api_client.post(
        "/api/v1/recommendations/analyze", json={"dataset_scope": "demo"}, headers=hdr
    )
    assert an.status_code == 201
    body = an.json()
    assert body["metric_verified_count"] == 6  # 3 detached EBS + 3 underutilized EC2
    assert body["billing_only_count"] >= 2

    recs = api_client.get("/api/v1/recommendations?dataset_scope=demo", headers=hdr).json()
    assert all(r["is_read_only"] is True for r in recs)
    assert all("formula" in r["explanation_json"] for r in recs)

    # Re-run skips duplicates
    an2 = api_client.post(
        "/api/v1/recommendations/analyze", json={"dataset_scope": "demo"}, headers=hdr
    ).json()
    assert an2["new_saved"] == 0

    # Accept & realize top recommendation -> savings_ledger funnel updates
    top = recs[0]
    assert (
        api_client.patch(
            f"/api/v1/recommendations/{top['id']}",
            json={"status": "accepted"},
            headers=hdr,
        ).status_code
        == 200
    )
    assert (
        api_client.patch(
            f"/api/v1/recommendations/{top['id']}",
            json={"status": "implemented_manual"},
            headers=hdr,
        ).status_code
        == 200
    )
    summary = api_client.get("/api/v1/savings/summary?dataset_scope=demo", headers=hdr).json()
    assert summary["accepted_monthly_savings"] == pytest.approx(top["estimated_monthly_savings"])
    assert summary["realized_monthly_savings"] == pytest.approx(top["estimated_monthly_savings"])


def test_billing_only_never_claims_idle(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "realopt@acme.example.com", "Real Opt Org")
    csv_bytes = (SAMPLE_DIR / "cloudguard_demo_aws_cur.csv").read_bytes()
    api_client.post(
        "/api/v1/imports/csv",
        files={"file": ("real.csv", csv_bytes, "text/csv")},
        headers=hdr,
    )
    api_client.post(
        "/api/v1/recommendations/analyze", json={"dataset_scope": "real"}, headers=hdr
    )
    recs = api_client.get("/api/v1/recommendations?dataset_scope=real", headers=hdr).json()
    assert len(recs) >= 1
    assert all(r["evidence_level"] == "billing_only" for r in recs)
    assert any(r["category"] == "telemetry_gap" for r in recs)
    assert all("underutilized" not in r["category"] for r in recs)
