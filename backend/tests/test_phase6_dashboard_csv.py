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
    db_path = tmp_path / "phase6_billing.db"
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


def test_csv_preview_upload_dedup_and_invalid_rows(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "csv@acme.example.com", "CSV Org")
    valid_bytes = (SAMPLE_DIR / "cloudguard_demo_aws_cur.csv").read_bytes()

    preview = api_client.post(
        "/api/v1/imports/csv/preview",
        files={"file": ("demo.csv", valid_bytes, "text/csv")},
        headers=hdr,
    )
    assert preview.status_code == 200
    assert preview.json()["can_import"] is True
    assert preview.json()["total_rows_sampled"] == 5

    # First upload inserts all 10 rows
    imp1 = api_client.post(
        "/api/v1/imports/csv",
        files={"file": ("demo.csv", valid_bytes, "text/csv")},
        headers=hdr,
    )
    assert imp1.status_code == 201
    j1 = imp1.json()
    assert j1["status"] == "completed"
    assert j1["inserted_rows"] == 10
    assert j1["skipped_duplicates"] == 0
    assert j1["error_rows"] == 0

    # Re-uploading identical CSV skips all 10 rows
    imp2 = api_client.post(
        "/api/v1/imports/csv",
        files={"file": ("demo.csv", valid_bytes, "text/csv")},
        headers=hdr,
    )
    assert imp2.status_code == 201
    assert imp2.json()["inserted_rows"] == 0
    assert imp2.json()["skipped_duplicates"] == 10

    # Malformed + formula-injection CSV rejected row by row
    bad_bytes = (SAMPLE_DIR / "invalid_test_cases.csv").read_bytes()
    imp_bad = api_client.post(
        "/api/v1/imports/csv",
        files={"file": ("bad.csv", bad_bytes, "text/csv")},
        headers=hdr,
    )
    assert imp_bad.status_code == 201
    assert imp_bad.json()["status"] == "failed"
    assert imp_bad.json()["inserted_rows"] == 0
    assert imp_bad.json()["error_rows"] == 4


def test_demo_seed_isolation_and_reset_preserves_real_data(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "iso@acme.example.com", "Isolation Org")
    valid_bytes = (SAMPLE_DIR / "cloudguard_demo_aws_cur.csv").read_bytes()

    api_client.post(
        "/api/v1/imports/csv",
        files={"file": ("real.csv", valid_bytes, "text/csv")},
        headers=hdr,
    )

    real_before = api_client.get(
        "/api/v1/dashboard/summary?dataset_scope=real&days=30", headers=hdr
    ).json()
    assert real_before["has_data"] is True
    assert real_before["record_count"] == 10
    assert real_before["total_spend"] == pytest.approx(357.14, rel=1e-2)

    # Demo scope is empty before seeding
    demo_empty = api_client.get(
        "/api/v1/dashboard/summary?dataset_scope=demo&days=30", headers=hdr
    ).json()
    assert demo_empty["has_data"] is False
    assert demo_empty["total_spend"] == 0.0

    # Seed 180-day synthetic dataset
    seed = api_client.post("/api/v1/demo/seed", headers=hdr)
    assert seed.status_code == 201
    s = seed.json()
    assert s["cost_records_inserted"] == 180 * 12
    assert s["inventory_items_inserted"] == 9
    assert s["metrics_rows_inserted"] == 150

    # Real scope total MUST remain completely untouched!
    real_after = api_client.get(
        "/api/v1/dashboard/summary?dataset_scope=real&days=30", headers=hdr
    ).json()
    assert real_after["total_spend"] == real_before["total_spend"]
    assert real_after["record_count"] == 10

    # Demo scope returns rich trend & breakdown
    trend_w = api_client.get(
        "/api/v1/dashboard/spend-trend?dataset_scope=demo&days=90&granularity=weekly",
        headers=hdr,
    ).json()
    assert len(trend_w["points"]) >= 12
    brk = api_client.get(
        "/api/v1/dashboard/breakdown?dataset_scope=demo&days=30", headers=hdr
    ).json()
    assert {item["name"] for item in brk["by_provider"]} == {"aws", "azure", "gcp"}

    # Reset demo purges synthetic rows without touching real CSV rows
    rst = api_client.delete("/api/v1/demo/reset", headers=hdr)
    assert rst.status_code == 200
    assert rst.json()["deleted_cost_records"] == 180 * 12

    demo_final = api_client.get(
        "/api/v1/dashboard/summary?dataset_scope=demo&days=30", headers=hdr
    ).json()
    assert demo_final["has_data"] is False
    real_final = api_client.get(
        "/api/v1/dashboard/summary?dataset_scope=real&days=30", headers=hdr
    ).json()
    assert real_final["record_count"] == 10


def test_rbac_and_tenant_isolation_for_imports(api_client: TestClient) -> None:
    admin_hdr = _signup_hdr(api_client, "a@orgiso.example.com", "Org Iso A")
    other_hdr = _signup_hdr(api_client, "b@orgiso.example.com", "Org Iso B")

    api_client.post(
        "/api/v1/org/members",
        json={
            "email": "v@orgiso.example.com",
            "full_name": "Viewer",
            "role": "viewer",
            "temporary_password": "ViewerPassword#1",
        },
        headers=admin_hdr,
    )
    v_tok = api_client.post(
        "/api/v1/auth/login",
        json={"email": "v@orgiso.example.com", "password": "ViewerPassword#1"},
    ).json()["access_token"]
    v_hdr = {"Authorization": f"Bearer {v_tok}"}

    assert api_client.post("/api/v1/demo/seed", headers=v_hdr).status_code == 403
    assert api_client.delete("/api/v1/demo/reset", headers=v_hdr).status_code == 403

    seeded = api_client.post("/api/v1/demo/seed", headers=admin_hdr).json()
    other_job = api_client.get(f"/api/v1/imports/{seeded['job_id']}", headers=other_hdr)
    assert other_job.status_code == 404
    other_sum = api_client.get(
        "/api/v1/dashboard/summary?dataset_scope=demo", headers=other_hdr
    ).json()
    assert other_sum["has_data"] is False
