from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

MIN_HISTORY_DAYS = 14
ROLLING_BASELINE_DAYS = 28


@dataclass(frozen=True)
class DetectedAnomaly:
    detected_date: date
    scope_type: str
    provider: str | None
    service_name: str | None
    region: str | None
    actual_cost: float
    expected_cost: float
    variance_amount: float
    variance_pct: float
    anomaly_score: float
    severity: str
    driver_type: str
    explanation: dict[str, Any]


def classify_severity(variance_pct: float, variance_amount: float, score: float) -> str:
    if (variance_pct >= 75.0 and variance_amount >= 500.0) or score >= 0.90:
        return "critical"
    if variance_pct >= 40.0 and variance_amount >= 200.0:
        return "high"
    if variance_pct >= 25.0 and variance_amount >= 75.0:
        return "medium"
    return "low"


def _classify_driver(
    prior_spend: float,
    usage_change_pct: float | None,
    unit_rate_change_pct: float | None,
) -> str:
    if prior_spend <= 0.01:
        return "new_service_launch"
    if usage_change_pct is None or unit_rate_change_pct is None:
        return "combined"
    vol_big = abs(usage_change_pct) >= 20.0
    rate_big = abs(unit_rate_change_pct) >= 15.0
    if vol_big and not rate_big:
        return "volume_spike"
    if rate_big and not vol_big:
        return "rate_change"
    return "combined"


def detect_slice_anomalies(
    df: pd.DataFrame,
    *,
    scope_type: str,
    provider: str | None,
    service_name: str | None,
    region: str | None = None,
    min_impact_usd: float = 25.0,
    min_variance_pct: float = 15.0,
    random_state: int = 42,
) -> list[DetectedAnomaly]:
    """Run hybrid trailing-window Robust Z-Score (MAD) + Isolation Forest on one daily slice.

    Expected DataFrame columns: ['usage_date', 'billed_cost'] and optional ['usage_quantity'].
    All baselines for day t strictly use prior observations (< t) to guarantee zero leakage.
    """
    if df.empty or len(df) < MIN_HISTORY_DAYS + 1:
        return []

    work = df.copy()
    work["usage_date"] = pd.to_datetime(work["usage_date"])
    work = work.sort_values("usage_date").reset_index(drop=True)
    work["billed_cost"] = work["billed_cost"].astype(float)
    if "usage_quantity" not in work.columns:
        work["usage_quantity"] = np.nan
    else:
        work["usage_quantity"] = pd.to_numeric(work["usage_quantity"], errors="coerce")

    shifted = work["billed_cost"].shift(1)
    roll = shifted.rolling(ROLLING_BASELINE_DAYS, min_periods=MIN_HISTORY_DAYS)
    work["roll_median"] = roll.median()
    work["roll_mad"] = roll.apply(
        lambda s: float(np.median(np.abs(s - np.median(s)))), raw=True
    )
    work["roll_mean_7"] = shifted.rolling(7, min_periods=3).mean()
    work["roll_mean_28"] = roll.mean()
    work["pct_change_1d"] = (work["billed_cost"] - shifted) / shifted.clip(lower=1e-3)
    work["ratio_7d"] = work["billed_cost"] / work["roll_mean_7"].clip(lower=1e-3)
    work["ratio_28d"] = work["billed_cost"] / work["roll_mean_28"].clip(lower=1e-3)

    dow = work["usage_date"].dt.day_of_week
    work["dow_sin"] = np.sin(2.0 * math.pi * dow / 7.0)
    work["dow_cos"] = np.cos(2.0 * math.pi * dow / 7.0)

    shifted_qty = work["usage_quantity"].shift(1)
    work["prior_qty_med"] = shifted_qty.rolling(ROLLING_BASELINE_DAYS, min_periods=7).median()
    unit_rate = work["billed_cost"] / work["usage_quantity"].clip(lower=1e-6)
    has_qty = work["usage_quantity"].notna() & (work["usage_quantity"] > 0)
    work["unit_rate"] = np.where(has_qty, unit_rate, np.nan)
    work["prior_rate_med"] = (
        work["unit_rate"].shift(1).rolling(ROLLING_BASELINE_DAYS, min_periods=7).median()
    )

    eligible = work.dropna(subset=["roll_median", "roll_mad"]).copy()
    if eligible.empty:
        return []

    feat_cols = ["billed_cost", "pct_change_1d", "ratio_7d", "ratio_28d", "dow_sin", "dow_cos"]
    X = eligible[feat_cols].replace([np.inf, -np.inf], 0.0).fillna(0.0).to_numpy()

    iso_scores = np.zeros(len(eligible), dtype=float)
    if len(eligible) >= 20:
        model = IsolationForest(
            n_estimators=120,
            contamination="auto",
            random_state=random_state,
        )
        model.fit(X)
        raw_decision = model.decision_function(X)
        iso_scores = 1.0 / (1.0 + np.exp(raw_decision * 12.0))

    findings: list[DetectedAnomaly] = []
    for idx, row in enumerate(eligible.itertuples(index=False)):
        actual = float(row.billed_cost)
        expected = float(row.roll_median)
        mad = max(float(row.roll_mad), expected * 0.03, 0.50)
        variance_amt = actual - expected
        variance_pct = (variance_amt / max(expected, 1e-3)) * 100.0

        if variance_amt < min_impact_usd or variance_pct < min_variance_pct:
            continue

        robust_z = 0.6745 * variance_amt / mad
        z_norm = min(1.0, max(0.0, robust_z / 6.0))
        iso_score = float(iso_scores[idx])
        ensemble_score = round(0.65 * z_norm + 0.35 * iso_score, 4)

        if robust_z < 3.2 and ensemble_score < 0.62:
            continue

        usage_chg: float | None = None
        rate_chg: float | None = None
        if (
            pd.notna(row.usage_quantity)
            and pd.notna(row.prior_qty_med)
            and float(row.prior_qty_med) > 0
        ):
            prior_q = float(row.prior_qty_med)
            usage_chg = round(((float(row.usage_quantity) - prior_q) / prior_q) * 100.0, 1)
        if (
            pd.notna(row.unit_rate)
            and pd.notna(row.prior_rate_med)
            and float(row.prior_rate_med) > 0
        ):
            prior_r = float(row.prior_rate_med)
            rate_chg = round(((float(row.unit_rate) - prior_r) / prior_r) * 100.0, 1)

        driver = _classify_driver(expected, usage_chg, rate_chg)
        severity = classify_severity(variance_pct, variance_amt, ensemble_score)

        target_label = service_name or (provider.upper() if provider else "Organization Total")
        summary = (
            f"{target_label} spent ${actual:,.2f} vs. trailing median ${expected:,.2f} "
            f"(+${variance_amt:,.2f}, +{variance_pct:.1f}%). "
            f"Classified as {driver.replace('_', ' ')} (robust Z={robust_z:.2f}, "
            f"IsolationForest={iso_score:.2f})."
        )

        findings.append(
            DetectedAnomaly(
                detected_date=row.usage_date.date(),
                scope_type=scope_type,
                provider=provider,
                service_name=service_name,
                region=region,
                actual_cost=round(actual, 4),
                expected_cost=round(expected, 4),
                variance_amount=round(variance_amt, 4),
                variance_pct=round(variance_pct, 2),
                anomaly_score=ensemble_score,
                severity=severity,
                driver_type=driver,
                explanation={
                    "summary": summary,
                    "expected_median_usd": round(expected, 2),
                    "mad_usd": round(float(row.roll_mad), 2),
                    "robust_z_score": round(robust_z, 2),
                    "isolation_forest_score": round(iso_score, 3),
                    "ensemble_score": ensemble_score,
                    "usage_change_pct": usage_chg,
                    "unit_rate_change_pct": rate_chg,
                    "baseline_window_days": ROLLING_BASELINE_DAYS,
                    "method": "Seasonal-Trailing MAD Robust Z-Score + IsolationForest",
                },
            )
        )

    return findings
