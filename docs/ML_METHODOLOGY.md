# CLOUDGUARD — AI/ML & Optimization Methodology

## 1. Anomaly Detection (Hybrid Statistical + ML)
- **Slices:** Org total, provider+service, account+service, region+service.
- **Minimum history:** 14 days per slice.
- **Detectors:**
  1. **Rolling Robust Z-Score (MAD):** `0.6745 * (x - median) / MAD` over a 28-day rolling baseline so prior spikes do not skew dispersion.
  2. **Isolation Forest (`scikit-learn`):** Features include daily cost, 1-day % change, 7-day rolling ratio, 30-day rolling ratio, and cyclical day-of-week encodings (`sin`/`cos`).
- **Materiality Gate:** Suppresses tiny alerts where `|actual - expected| < org.anomaly_min_impact` (default `$25`) or `< 15%`.
- **Severity Tiers:**
  - `critical`: `>=75%` and `>=$500` (or ensemble score `>=0.90`)
  - `high`: `>=40%` and `>=$200`
  - `medium`: `>=25%` and `>=$75`
  - `low`: `>=15%` and `>=$25`
- **Explainability:** Top contributing services/regions/usage types + driver classification (`volume_spike`, `rate_change`, `new_service_launch`, `combined`).

## 2. Time-Series Forecasting (Zero Data Leakage)
- **Strict Rules:**
  - Chronological splits only (never random shuffle).
  - Expanding-window walk-forward validation.
  - Lag (`1, 7, 14, 28`) and rolling statistics (`mean_7`, `std_7`, `mean_28`) strictly shifted prior to target date.
- **Minimum History Gates:** `>=30d` (7-day forecast), `>=60d` (30-day forecast), `>=120d` (90-day forecast). Returns `insufficient_data` cleanly when unmet.
- **Models Compared:**
  1. `Seasonal Naive` (`ŷ(t) = y(t-7)`) — mandatory benchmark.
  2. `Ridge` regression with lags, trend, calendar flags, and Fourier seasonality terms.
  3. `HistGradientBoostingRegressor` (`scikit-learn`) with L2 regularization.
- **Prediction Intervals (80% & 95%):** Derived from empirical out-of-fold validation residuals scaled by horizon step (conformal quantile approach), not fixed percentages.
- **Evaluation Metrics Stored:** `MAE`, `RMSE`, `sMAPE`, `WAPE`, `baseline_wape`, `beats_baseline`, `coverage_80_pct`.

## 3. Evidence-Tiered Optimization Engine
- **`metric_verified`:** Unattached EBS volumes (`resource_inventory.state == 'available'`) and underutilized compute / right-sizing (`resource_metrics` p95 CPU `<10%` over `>=14` days).
- **`billing_only`:** Storage tier upgrades (`gp2` → `gp3`), steady-baseline Savings Plan eligibility, network transfer spikes, and explicit **`telemetry_gap`** review items. **Never claims a resource is "idle" solely from billing data.**
- All recommendations carry `is_read_only = true`, explicit formula breakdown, assumptions, limitations, and manual remediation guidance.

## 4. Synthetic Demo Dataset Separation
The seeder creates 180 days of realistic multi-cloud (AWS/Azure/GCP) billing records with weekly seasonality, organic growth, 4 injected anomalies, 5 teams, 8 projects, 20 resource inventory items, and 30 days of telemetry metrics. Every row is stamped `data_source='synthetic_demo'` and `is_demo=true`.
