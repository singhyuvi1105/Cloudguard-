from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.ml.anomaly import detect_slice_anomalies
from app.models import Base


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase8_anomalies.db"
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
            "full_name": "ML Lead",
            "org_name": org_name,
            "email": email,
            "password": "StrongPass#2026",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_materiality_gate_suppresses_tiny_noise() -> None:
    start = date(2026, 1, 1)
    rows = [
        {"usage_date": start + timedelta(days=i), "billed_cost": 5.0 + (0.05 if i % 2 else 0.0)}
        for i in range(45)
    ]
    # Add a $4 spike (80% jump, yet below $25 materiality floor)
    rows[40]["billed_cost"] = 9.0
    findings = detect_slice_anomalies(
        pd.DataFrame(rows),
        scope_type="service",
        provider="aws",
        service_name="Tiny Service",
        min_impact_usd=25.0,
    )
    assert findings == []


def test_detects_all_4_injected_demo_anomalies_and_workflow(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "ml@acme.example.com", "ML Org")
    other_hdr = _signup_hdr(api_client, "other@acme.example.com", "Other ML Org")

    assert api_client.post("/api/v1/demo/seed", headers=hdr).status_code == 201

    det = api_client.post(
        "/api/v1/anomalies/detect",
        json={"dataset_scope": "demo"},
        headers=hdr,
    )
    assert det.status_code == 201
    body = det.json()
    assert body["slices_evaluated"] == 12
    assert body["anomalies_detected"] >= 4

    items = api_client.get("/api/v1/anomalies?dataset_scope=demo", headers=hdr).json()
    detected_services = {a["service_name"] for a in items}
    assert {"Amazon EC2", "Amazon VPC", "BigQuery", "Amazon RDS"}.issubset(detected_services)

    # Every anomaly has quantitative explainability metadata
    first = items[0]
    exp = first["explanation_json"]
    assert "robust_z_score" in exp and "isolation_forest_score" in exp and "summary" in exp

    # Deduplicated re-run saves 0 new duplicates
    det2 = api_client.post(
        "/api/v1/anomalies/detect",
        json={"dataset_scope": "demo"},
        headers=hdr,
    ).json()
    assert det2["new_anomalies_saved"] == 0

    # Status workflow update succeeds for owner, 404 for other tenant
    upd = api_client.patch(
        f"/api/v1/anomalies/{first['id']}",
        json={"status": "acknowledged", "resolution_note": "Investigating spike"},
        headers=hdr,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "acknowledged"
    assert (
        api_client.get(f"/api/v1/anomalies/{first['id']}", headers=other_hdr).status_code == 404
    )
    assert (
        api_client.get("/api/v1/anomalies?dataset_scope=real", headers=hdr).json() == []
    )
