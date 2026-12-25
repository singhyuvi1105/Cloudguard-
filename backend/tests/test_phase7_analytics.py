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


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase7_analytics.db"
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


def _setup_seeded_org(client: TestClient, email: str, org_name: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Analyst",
            "org_name": org_name,
            "email": email,
            "password": "StrongPass#2026",
        },
    )
    assert resp.status_code == 201
    hdr = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    seed = client.post("/api/v1/demo/seed", headers=hdr)
    assert seed.status_code == 201
    return hdr


def test_analytics_reconciliation_unallocated_and_multicloud(api_client: TestClient) -> None:
    hdr = _setup_seeded_org(api_client, "an@acme.example.com", "Analytics Org")

    ts = api_client.get(
        "/api/v1/analytics/timeseries?dataset_scope=demo&days=30", headers=hdr
    ).json()
    svc = api_client.get(
        "/api/v1/analytics/breakdown?dataset_scope=demo&dimension=service&days=30", headers=hdr
    ).json()
    reg = api_client.get(
        "/api/v1/analytics/breakdown?dataset_scope=demo&dimension=region&days=30", headers=hdr
    ).json()

    # Totals reconcile closely across dimensions
    assert abs(ts["total_spend"] - svc["total_spend"]) < 0.05
    assert abs(ts["total_spend"] - reg["total_spend"]) < 0.05

    # Allocation explicitly surfaces Unallocated spend (services 10 & 11 have no project/team)
    alloc = api_client.get(
        "/api/v1/analytics/allocation?dataset_scope=demo&days=30", headers=hdr
    ).json()
    assert alloc["unallocated_spend"] > 0
    assert any(item["is_unallocated"] for item in alloc["by_team"])

    # Multi-cloud comparison covers all 3 providers & category sums match provider totals
    mc = api_client.get(
        "/api/v1/analytics/multi-cloud?dataset_scope=demo&days=30", headers=hdr
    ).json()
    assert set(mc["provider_totals"].keys()) == {"aws", "azure", "gcp"}
    assert mc["provider_totals"]["aws"] > mc["provider_totals"]["azure"] > 0
    cat_sum = sum(c["total"] for c in mc["categories"])
    prov_sum = sum(mc["provider_totals"].values())
    assert abs(cat_sum - prov_sum) < 0.1

    # Movers & paginated ledger
    movers = api_client.get(
        "/api/v1/analytics/movers?dataset_scope=demo&days=30", headers=hdr
    ).json()
    assert "risers" in movers and "fallers" in movers

    ledger = api_client.get(
        "/api/v1/analytics/records?dataset_scope=demo&days=30&limit=10&offset=0&sort_by=billed_cost",
        headers=hdr,
    ).json()
    assert ledger["total_rows"] == 30 * 12
    assert len(ledger["items"]) == 10
    assert ledger["items"][0]["billed_cost"] >= ledger["items"][-1]["billed_cost"]
