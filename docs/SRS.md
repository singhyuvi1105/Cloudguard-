# CLOUDGUARD — Software Requirements Specification (SRS)

**Version:** 1.0  
**Project:** CLOUDGUARD – Intelligent Cloud Cost Optimization & FinOps Platform  
**Status:** Approved Baseline (Phase 2)  
**Target Environment:** Windows 10/11, VS Code, PowerShell, Docker Desktop  

## 1. Purpose & Vision
CLOUDGUARD is a multi-tenant Cloud Cost Optimization & FinOps SaaS platform designed to give engineering, finance, and leadership teams accurate visibility into cloud spending, automated anomaly detection with root-cause attribution, leakage-free ML cost forecasting, evidence-backed optimization recommendations, budget threshold alerting, and executive reporting.

## 2. Non-Negotiable Integrity Principles
1. **Strictly Read-Only:** CLOUDGUARD never creates, modifies, stops, or deletes cloud resources.
2. **Evidence-Based Recommendations:** Never labels a resource "idle" solely from billing records. Every recommendation states its `evidence_level` (`metric_verified` vs. `billing_only`).
3. **Strict Data Separation:** Real (`csv_import`, `live_aws`, `live_azure`, `live_gcp`) and synthetic (`synthetic_demo`) records are strictly isolated via `data_source` and `is_demo` flags.
4. **Honest AI/ML:** Forecasts use chronological splits, walk-forward validation, a mandatory `Seasonal Naive` baseline, and empirical residual prediction intervals. No hardcoded predictions are ever returned as ML output.
5. **Defense-in-Depth Multi-Tenancy:** Every tenant entity is scoped by `org_id` in both SQLAlchemy repositories and PostgreSQL Row-Level Security (RLS).

## 3. User Roles (RBAC)
| Role | Capabilities |
| :--- | :--- |
| **Admin** | Full org control, member management & RBAC, cloud credentials & sync, CSV imports, teams/projects, ML runs, budgets, recommendations, reports, audit logs, settings. |
| **Finance Manager** | Dashboards/analytics, CSV imports, budgets & thresholds, forecasts & simulations, recommendation workflow & realized savings, reports, teams/projects allocation. No user/cloud-credential admin. |
| **Viewer** | Read-only access to dashboards, analytics, anomalies, forecasts, recommendations, budgets, reports download, notifications, and own profile. |

## 4. Functional Requirements Summary
- **FR-01 Auth & Tenancy:** Signup (creates org + Admin), login (Argon2id + 15m JWT + rotating 7d HttpOnly refresh cookie), logout, member invites, role management, profile, org settings, audit log.
- **FR-02 Dashboard:** Period totals, daily/weekly/monthly interactive charts, provider/service breakdowns, budget utilization, estimated savings, active anomalies, persistent dataset scope toggle/banner.
- **FR-03 Cloud Integration & CSV Import:** Hexagonal adapter pattern (`AWS` implemented first; `Azure`/`GCP` adapter-ready interfaces marked planned). STS AssumeRole + External ID (primary) and encrypted read-only IAM keys (fallback). Read-only connection verification. Async CSV upload with preview, row-level errors, and row-hash deduplication. Isolated 180-day synthetic demo seeder.
- **FR-04 Cost Analytics:** Historical spend, period-over-period comparisons, service/region/provider/account/team/project breakdowns, rising/falling movers, explicit `Unallocated` slice, multi-cloud comparison, paginated cost ledger.
- **FR-05 AI Anomaly Detection:** Hybrid Seasonal MAD + Isolation Forest + materiality filter; severity (`low`/`medium`/`high`/`critical`); structured root-cause explainability (`volume_spike`, `rate_change`, `new_service_launch`, `combined`); status workflow.
- **FR-06 AI Forecasting:** 7/30/90-day forecasts, 80% and 95% empirical prediction intervals, walk-forward backtest metrics (`MAE`, `RMSE`, `sMAPE`, `WAPE`, `baseline_wape`, `beats_baseline`), history gates (`>=30d` / `>=60d` / `>=120d`).
- **FR-07 Optimization Engine:** Unattached storage, underutilized compute, right-sizing, storage tier (`gp2`→`gp3`), commitment coverage (SP/RI), network transfer review, and telemetry-gap nudges. Explicit formula breakdown, assumptions, manual steps, and `savings_ledger` funnel.
- **FR-08 Budgets & Alerts:** Monthly budgets scoped by org/provider/account/service/team/project; configurable 50%, 75%, 90%, 100% + forecast overrun alerts; deduplicated alert firing; in-app notification center.
- **FR-09 Reports & Exports:** Pure-Python **ReportLab** executive PDF reports (monthly summary, savings, anomaly digest) and formula-escaped CSV exports generated asynchronously via Celery.
- **FR-10 Advanced Features:** Deterministic What-If Cost Simulation, Multi-Cloud comparison, Team/Project allocation, Savings funnel tracking, and Explainable AI drawers across anomalies, forecasts, and recommendations.

## 5. UI Pages (14 Routes)
`/` (Landing), `/login`, `/signup`, `/dashboard`, `/cloud-accounts`, `/analytics`, `/anomalies`, `/forecasting`, `/recommendations`, `/budgets`, `/reports`, `/notifications`, `/settings`, `/profile`.

## 6. Non-Functional Requirements
- **Performance:** Dashboard & analytics p95 `< 500 ms` on 100k rows/org with composite indexes & Redis cache; 50k CSV rows ingested asynchronously `< 30 s`.
- **Security:** OWASP ASVS basics — Argon2id, HttpOnly/SameSite cookies, RLS non-superuser DB role, Fernet secret encryption, rate limiting, CSV formula neutralization, strict CORS/Pydantic validation.
- **Reliability:** Idempotent ingestion (`row_hash`) & deduplicated budget alerts; retry with exponential backoff on transient cloud throttling.
- **UX:** Dark/light themes, responsive collapsible sidebar, WCAG AA contrast, explicit Loading, Empty, Error, and Success states on every data view.
- **Testability:** Unit (pytest, Vitest), integration (PostgreSQL + RLS), and E2E (Playwright) tests.
