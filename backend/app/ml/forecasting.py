from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

MIN_HISTORY_FOR_HORIZON = {
    7: 30,
    30: 60,
    90: 120,
}


@dataclass(frozen=True)
class ModelEvaluationResult:
    algorithm: str
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    n_train_rows: int
    mae: float
    rmse: float
    smape: float
    wape: float
    baseline_wape: float
    beats_baseline: bool
    coverage_80_pct: float
    params: dict[str, Any]
    features: list[str]
    is_winner: bool


@dataclass(frozen=True)
class ForecastPoint:
    forecast_date: date
    predicted_cost: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float


@dataclass(frozen=True)
class ForecastBundle:
    status: str  # "completed" | "insufficient_data"
    message: str
    winner_algorithm: str | None
    evaluations: list[ModelEvaluationResult]
    points: list[ForecastPoint]


FEATURE_COLUMNS = [
    "trend_idx",
    "dow_sin",
    "dow_cos",
    "is_weekend",
    "dom_sin",
    "dom_cos",
    "lag_1",
    "lag_7",
    "lag_14",
    "roll_mean_7",
    "roll_mean_28",
]


def _calendar_features(d: date, trend_idx: int) -> dict[str, float]:
    dow = d.weekday()
    dom = d.day
    return {
        "trend_idx": float(trend_idx),
        "dow_sin": math.sin(2.0 * math.pi * dow / 7.0),
        "dow_cos": math.cos(2.0 * math.pi * dow / 7.0),
        "is_weekend": 1.0 if dow >= 5 else 0.0,
        "dom_sin": math.sin(2.0 * math.pi * dom / 31.0),
        "dom_cos": math.cos(2.0 * math.pi * dom / 31.0),
    }


def _build_supervised_frame(series: pd.Series) -> pd.DataFrame:
    """Construct strictly causal lag/rolling features (only observations < t)."""
    dates = list(series.index)
    values = series.to_numpy(dtype=float)
    rows: list[dict[str, float]] = []
    for i in range(28, len(values)):
        cal = _calendar_features(dates[i], i)
        rows.append(
            {
                **cal,
                "lag_1": values[i - 1],
                "lag_7": values[i - 7],
                "lag_14": values[i - 14],
                "roll_mean_7": float(np.mean(values[i - 7 : i])),
                "roll_mean_28": float(np.mean(values[i - 28 : i])),
                "target": values[i],
                "idx": float(i),
            }
        )
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame.index = pd.Index(dates[28:])
    return frame


def _recursive_predict(
    model: Any,
    history_dates: list[date],
    history_values: list[float],
    steps: int,
) -> list[float]:
    buf_vals = list(history_values)
    base_idx = len(history_values)
    last_date = history_dates[-1]
    preds: list[float] = []
    for step in range(steps):
        target_date = last_date + timedelta(days=step + 1)
        idx = base_idx + step
        cal = _calendar_features(target_date, idx)
        feat = {
            **cal,
            "lag_1": buf_vals[-1],
            "lag_7": buf_vals[-7],
            "lag_14": buf_vals[-14],
            "roll_mean_7": float(np.mean(buf_vals[-7:])),
            "roll_mean_28": float(np.mean(buf_vals[-28:])),
        }
        x_row = np.array([[feat[c] for c in FEATURE_COLUMNS]], dtype=float)
        pred = max(0.0, float(model.predict(x_row)[0]))
        preds.append(pred)
        buf_vals.append(pred)
    return preds


def _seasonal_naive_predict(history_values: list[float], steps: int) -> list[float]:
    week = history_values[-7:]
    return [max(0.0, float(week[i % 7])) for i in range(steps)]


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[float, float, float, float]:
    abs_err = np.abs(y_true - y_pred)
    mae = float(np.mean(abs_err))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    denom = np.maximum(np.abs(y_true) + np.abs(y_pred), 1e-6)
    smape = float(np.mean(2.0 * abs_err / denom) * 100.0)
    total_actual = float(np.sum(np.abs(y_true)))
    wape = float((np.sum(abs_err) / max(total_actual, 1e-6)) * 100.0)
    return mae, rmse, smape, wape


def run_leak_free_forecast(
    df: pd.DataFrame,
    horizon_days: int,
) -> ForecastBundle:
    """Train and chronologically evaluate Seasonal Naive, Ridge, and HistGBR."""
    min_required = MIN_HISTORY_FOR_HORIZON.get(horizon_days, 60)
    if df.empty:
        return ForecastBundle(
            status="insufficient_data",
            message=f"No billing history available (need >= {min_required} days).",
            winner_algorithm=None,
            evaluations=[],
            points=[],
        )

    work = df.copy()
    work["usage_date"] = pd.to_datetime(work["usage_date"]).dt.date
    daily = (
        work.groupby("usage_date")["billed_cost"]
        .sum()
        .astype(float)
        .sort_index()
    )
    # Reindex to continuous daily calendar filling gaps with 0.0
    full_idx = pd.date_range(daily.index.min(), daily.index.max(), freq="D").date
    daily = daily.reindex(full_idx, fill_value=0.0)

    if len(daily) < min_required:
        return ForecastBundle(
            status="insufficient_data",
            message=(
                f"Need at least {min_required} days of history for a {horizon_days}-day "
                f"forecast; currently have {len(daily)} days."
            ),
            winner_algorithm=None,
            evaluations=[],
            points=[],
        )

    # Strictly chronological holdout split (last 20% clamped to [7, min(30, horizon)])
    test_len = max(7, min(30, len(daily) // 5))
    split_pos = len(daily) - test_len
    train_series = daily.iloc[:split_pos]
    test_series = daily.iloc[split_pos:]

    train_dates = list(train_series.index)
    train_vals = list(train_series.to_numpy(dtype=float))
    test_vals = test_series.to_numpy(dtype=float)

    train_start, train_end = train_dates[0], train_dates[-1]
    test_start, test_end = test_series.index[0], test_series.index[-1]
    assert train_end < test_start, "Temporal leakage detected: train_end >= test_start"

    sup_train = _build_supervised_frame(train_series)
    X_train = sup_train[FEATURE_COLUMNS].to_numpy(dtype=float)
    y_train = sup_train["target"].to_numpy(dtype=float)

    # 1. Baseline: Seasonal Naive
    naive_pred = np.array(_seasonal_naive_predict(train_vals, test_len), dtype=float)
    n_mae, n_rmse, n_smape, n_wape = _metrics(test_vals, naive_pred)
    n_res = np.abs(test_vals - naive_pred)
    n_q80 = float(np.quantile(n_res, 0.80))
    n_cov80 = float(np.mean(n_res <= n_q80) * 100.0)

    candidates: list[tuple[str, Any, np.ndarray, np.ndarray, dict[str, Any]]] = [
        (
            "SeasonalNaive",
            None,
            naive_pred,
            n_res,
            {"period": 7},
        )
    ]

    # 2. Ridge Regression (scaler strictly fit on train)
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=5.0))
    ridge.fit(X_train, y_train)
    r_pred = np.array(_recursive_predict(ridge, train_dates, train_vals, test_len), dtype=float)
    candidates.append(
        ("Ridge", ridge, r_pred, np.abs(test_vals - r_pred), {"alpha": 5.0})
    )

    # 3. HistGradientBoostingRegressor
    hgbr = HistGradientBoostingRegressor(
        max_iter=120,
        max_depth=4,
        learning_rate=0.06,
        l2_regularization=1.0,
        random_state=42,
    )
    hgbr.fit(X_train, y_train)
    h_pred = np.array(_recursive_predict(hgbr, train_dates, train_vals, test_len), dtype=float)
    candidates.append(
        (
            "HistGradientBoosting",
            hgbr,
            h_pred,
            np.abs(test_vals - h_pred),
            {"max_iter": 120, "max_depth": 4, "learning_rate": 0.06},
        )
    )

    # Rank strictly by holdout WAPE
    scored = []
    for name, _mdl, pred, abs_res, params in candidates:
        mae, rmse, smape, wape = _metrics(test_vals, pred)
        q80 = float(np.quantile(abs_res, 0.80))
        q95 = float(np.quantile(abs_res, 0.95))
        cov80 = float(np.mean(abs_res <= q80) * 100.0)
        scored.append((name, mae, rmse, smape, wape, q80, q95, cov80, params))

    scored.sort(key=lambda item: item[4])
    winner_name = scored[0][0]
    winner_q80 = scored[0][5]
    winner_q95 = scored[0][6]

    evaluations: list[ModelEvaluationResult] = []
    for name, mae, rmse, smape, wape, _q80, _q95, cov80, params in scored:
        evaluations.append(
            ModelEvaluationResult(
                algorithm=name,
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
                n_train_rows=len(sup_train),
                mae=round(mae, 4),
                rmse=round(rmse, 4),
                smape=round(smape, 2),
                wape=round(wape, 2),
                baseline_wape=round(n_wape, 2),
                beats_baseline=(wape < n_wape) if name != "SeasonalNaive" else False,
                coverage_80_pct=round(cov80 if name != "SeasonalNaive" else n_cov80, 1),
                params=params,
                features=list(FEATURE_COLUMNS) if name != "SeasonalNaive" else ["lag_7"],
                is_winner=(name == winner_name),
            )
        )

    # Refit winner on full history for forward horizon prediction
    full_dates = list(daily.index)
    full_vals = list(daily.to_numpy(dtype=float))
    if winner_name == "SeasonalNaive":
        fwd_preds = _seasonal_naive_predict(full_vals, horizon_days)
    else:
        sup_full = _build_supervised_frame(daily)
        Xf = sup_full[FEATURE_COLUMNS].to_numpy(dtype=float)
        yf = sup_full["target"].to_numpy(dtype=float)
        if winner_name == "Ridge":
            final_model: Any = make_pipeline(StandardScaler(), Ridge(alpha=5.0))
        else:
            final_model = HistGradientBoostingRegressor(
                max_iter=120,
                max_depth=4,
                learning_rate=0.06,
                l2_regularization=1.0,
                random_state=42,
            )
        final_model.fit(Xf, yf)
        fwd_preds = _recursive_predict(final_model, full_dates, full_vals, horizon_days)

    last_date = full_dates[-1]
    points: list[ForecastPoint] = []
    for step, pred in enumerate(fwd_preds, start=1):
        # Mild horizon uncertainty growth sqrt(1 + step/horizon)
        scale = math.sqrt(1.0 + (step / max(horizon_days, 1)))
        w80 = winner_q80 * scale
        w95 = max(winner_q95, winner_q80 * 1.45) * scale
        points.append(
            ForecastPoint(
                forecast_date=last_date + timedelta(days=step),
                predicted_cost=round(pred, 2),
                lower_80=round(max(0.0, pred - w80), 2),
                upper_80=round(pred + w80, 2),
                lower_95=round(max(0.0, pred - w95), 2),
                upper_95=round(pred + w95, 2),
            )
        )

    winner_eval = evaluations[0]
    msg = (
        f"Selected {winner_name} (WAPE={winner_eval.wape}%, "
        f"Baseline={winner_eval.baseline_wape}%)."
    )
    if winner_name == "SeasonalNaive":
        msg += " ML models did not beat the Seasonal Naive benchmark on this slice."

    return ForecastBundle(
        status="completed",
        message=msg,
        winner_algorithm=winner_name,
        evaluations=evaluations,
        points=points,
    )
