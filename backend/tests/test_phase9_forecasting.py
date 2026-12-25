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
from app.ml.forecasting import run_leak_free_forecast
from app.models import Base


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase9_forecast.db"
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
            "full_name": "Forecast Lead",
            "org_name": org_name,
            "email": email,
            "password": "StrongPass#2026",
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_insufficient_history_returns_honest_status() -> None:
    start = date(2026, 1, 1)
    short_df = pd.DataFrame(
        [{"usage_date": start + timedelta(days=i), "billed_cost": 100.0} for i in range(15)]
    )
    bundle = run_leak_free_forecast(short_df, horizon_days=30)
    assert bundle.status == "insufficient_data"
    assert bundle.points == []
    assert bundle.winner_algorithm is None


def test_forecast_training_no_leakage_intervals_and_simulation(api_client: TestClient) -> None:
    hdr = _signup_hdr(api_client, "fc@acme.example.com", "Forecast Org")
    other_hdr = _signup_hdr(api_client, "other@fc.example.com", "Other FC Org")
    assert api_client.post("/api/v1/demo/seed", headers=hdr).status_code == 201

    tr = api_client.post(
        "/api/v1/forecasts/train",
        json={"dataset_scope": "demo", "horizon_days": 30},
        headers=hdr,
    )
    assert tr.status_code == 201
    body = tr.json()
    assert body["status"] == "completed"
    assert body["points_saved"] == 30
    assert len(body["runs"]) == 3  # SeasonalNaive, Ridge, HistGradientBoosting

    # Explicit zero-leakage check on every model run
    for run in body["runs"]:
        assert run["train_end"] < run["test_start"]
        assert run["wape"] is not None and run["baseline_wape"] is not None

    view = api_client.get(
        "/api/v1/forecasts?dataset_scope=demo&horizon_days=30", headers=hdr
    ).json()
    pred_pts = [p for p in view["series"] if p["predicted_cost"] is not None]
    assert len(pred_pts) == 30
    for pt in pred_pts:
        assert pt["lower_95"] <= pt["lower_80"] <= pt["predicted_cost"]
        assert pt["predicted_cost"] <= pt["upper_80"] <= pt["upper_95"]

    # Deterministic What-If simulation + save/list/delete + cross-tenant 404
    sim = api_client.post(
        "/api/v1/simulations/run",
        json={
            "name": "30% Savings Plan",
            "dataset_scope": "demo",
            "monthly_growth_pct": 5.0,
            "savings_plan_shift_pct": 40.0,
            "rightsizing_savings_pct": 10.0,
            "storage_tier_shift_pct": 50.0,
            "save_scenario": True,
        },
        headers=hdr,
    )
    assert sim.status_code == 200
    s = sim.json()
    assert s["id"] is not None
    assert s["baseline_monthly_cost"] > 0
    assert s["projected_monthly_cost"] < s["baseline_monthly_cost"] * 1.05
    assert api_client.delete(f"/api/v1/simulations/{s['id']}", headers=other_hdr).status_code == 404
    assert api_client.delete(f"/api/v1/simulations/{s['id']}", headers=hdr).status_code == 200
