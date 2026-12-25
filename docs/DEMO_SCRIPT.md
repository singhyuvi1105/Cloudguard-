# CLOUDGUARD — B.Tech Final-Year Technical Demo & Viva Script

## Recommended 8-Minute Walkthrough
1. **Landing Page (`/`) — 30s:** Explain CLOUDGUARD's 3 integrity guarantees: strictly read-only cloud posture, real vs. synthetic data isolation, and leakage-free ML evaluation.
2. **Auth, RBAC & Audit (`/signup`, `/settings`) — 60s:** Create an organization (`admin` role), open `/settings`, add a team/project, and show append-only `audit_logs`. Explain Argon2id, in-memory 15m JWT, rotating HttpOnly refresh cookies w/ reuse revocation, and PostgreSQL RLS.
3. **CSV Import & Isolated Demo Dataset (`/cloud-accounts`) — 60s:**
   - Upload `sample_data/cloudguard_demo_aws_cur.csv` → **10 real rows inserted**. Re-upload → **10 duplicates skipped** (SHA-256 `row_hash`).
   - Click **Seed 180-Day Demo Data** → **2,160 synthetic rows** tagged `is_demo=true`. Show that switching the topbar Scope toggle proves zero cross-contamination between `Live / Imported` and `Demo Dataset`.
4. **Executive Dashboard (`/dashboard`) — 45s:** Switch `30d`/`90d`/`180d` and `daily`/`weekly`/`monthly` charts.
5. **Cost Analytics (`/analytics`) — 45s:** Show service/region charts, Top Risers & Fallers, explicit **Unallocated** spend in Team & Project allocation, normalized Multi-Cloud comparison matrix, and paginated Cost Ledger.
6. **AI Anomaly Detection (`/anomalies`) — 60s:** Click **Run Detection** → highlights the 4 injected spikes (`Amazon EC2`, `Amazon VPC`, `BigQuery`, `Amazon RDS`). Click a row to open the Explainability Panel showing MAD dispersion, Robust Z-score, Isolation Forest score, and driver type.
7. **Leak-Free ML Forecasting & What-If Simulator (`/forecasting`) — 60s:** Train 30-day forecast. Highlight the ML Model Evaluation table comparing **Seasonal Naive**, **Ridge**, and **HistGradientBoostingRegressor** (`train_end < test_start`, real `WAPE`, empirical 80/95% bands). Run & save a What-If scenario.
8. **Optimization Engine (`/recommendations`) — 60s:** Click **Analyze Spend** → show `metric_verified` (detached EBS + underutilized EC2 from CPU telemetry) vs. `billing_only` (`gp2`→`gp3`, Savings Plan floor, and `telemetry_gap`). Emphasize **zero auto-deletion** and show **Identified → Accepted → Realized** funnel math.
9. **Budgets, Alerts & Reports (`/budgets`, `/notifications`, `/reports`) — 60s:** Create a low monthly budget to trigger all 4 deduplicated thresholds (50%, 75%, 90%, 100%), open `/notifications`, and generate/download a pure-Python **ReportLab PDF** executive report and sanitized CSV export.

## Likely Viva Questions & Crisp Answers
- **Q: Why PostgreSQL RLS in addition to `WHERE org_id = ?`?**  
  *Defense-in-depth:* if a developer ever forgets an `org_id` filter, PostgreSQL itself enforces tenant isolation under the non-superuser `cloudguard_app` role (`NOBYPASSRLS`).
- **Q: Why do you never call a resource "idle" from billing data?**  
  Billing shows *cost*, not *utilization*. A database costing $200/mo could be serving peak prod traffic. We require `>=14d` CloudWatch telemetry before issuing `metric_verified` right-sizing recommendations.
- **Q: How did you prevent ML data leakage in forecasting?**  
  Strict chronological holdout split (`assert train_end < test_start`), `StandardScaler` fit strictly on train, causal lag/rolling features computed only from observations `< t`, and mandatory `Seasonal Naive` benchmark.
- **Q: Why ReportLab instead of WeasyPrint?**  
  Pure Python with zero native Cairo/GTK dependencies on Windows, deterministic vector PDFs, and zero SSRF surface.
