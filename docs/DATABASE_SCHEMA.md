# CLOUDGUARD — Database Schema & RLS Specification

**Engine:** PostgreSQL 16  
**ORM:** SQLAlchemy 2.0 (typed mapped columns)  
**Migrations:** Alembic  
**Conventions:** `UUID` primary keys, `TIMESTAMPTZ` UTC timestamps, `NUMERIC(18, 6)` monetary amounts.

## 1. Entity Groups

### 1.1 Identity, Tenancy & Governance
- `organizations` — tenant root, currency, fiscal start day, anomaly materiality threshold, default `dataset_scope`.
- `users` — global identities (`lower(email)` unique index, Argon2id `password_hash`).
- `org_memberships` — `(org_id, user_id)` unique, `role` (`admin` | `finance_manager` | `viewer`), `status`.
- `refresh_tokens` — hashed refresh tokens (`token_hash` unique), `family_id` for reuse revocation.
- `audit_logs` — append-only log of auth, RBAC, cloud credential, budget, and workflow changes.

### 1.2 Allocation & Cloud Integration
- `teams` — `(org_id, name)` unique, cost center metadata.
- `projects` — `(org_id, name)` unique, optional `team_id`, `environment`, `tag_match_json`.
- `cloud_accounts` — provider (`aws` | `azure` | `gcp`), `auth_mode`, encrypted `external_id_enc` / `credentials_enc`, `is_read_only_verified`, `has_telemetry_access`, `is_demo`, sync status.
- `billing_import_jobs` — tracks CSV uploads, AWS syncs, and synthetic seeding with `file_sha256`, row counts, and `error_summary_json`.

### 1.3 Unified Billing Fact & Telemetry (FOCUS-Inspired)
- `cost_records` — canonical daily billing ledger:
  - `org_id`, `cloud_account_id`, `import_job_id`, `team_id`, `project_id`
  - `usage_date`, `billing_period_start`, `provider`, `service_name`, `service_category`, `region`, `resource_id`, `usage_type`, `charge_category`
  - `usage_quantity`, `usage_unit`, `billed_cost`, `effective_cost`, `currency`
  - `tags_json` (GIN indexed), `data_source` (`synthetic_demo` | `csv_import` | `live_aws` | `live_azure` | `live_gcp`), `is_demo` (boolean), `row_hash` (SHA-256 deduplication key)
  - Constraints: `UNIQUE(org_id, row_hash)`
  - Indexes: `(org_id, is_demo, usage_date DESC)`, `(org_id, is_demo, provider, service_name, usage_date)`, `(org_id, team_id, project_id, usage_date)`
- `resource_inventory` — observed EC2/EBS/RDS/LB metadata & attachment state (`available` vs `in-use`).
- `resource_metrics` — daily CloudWatch CPU (`avg`, `p95`, `max`), memory, network I/O metrics linked to `resource_inventory`.

### 1.4 AI/ML, Anomalies, Forecasting & Optimization
- `ml_model_runs` — tracks algorithm, chronological train/test windows, `mae`, `rmse`, `smape`, `wape`, `baseline_wape`, `beats_baseline`, `coverage_80_pct`, features, hyperparameters, `is_active`.
- `anomalies` — detected deviations with `actual_cost`, `expected_cost`, `variance_amount`, `variance_pct`, `anomaly_score`, `severity`, `driver_type`, `explanation_json`, workflow `status`.
- `forecasts` — 7/30/90-day daily predictions with `predicted_cost`, `lower_80`, `upper_80`, `lower_95`, `upper_95` linked to `ml_run_id`.
- `recommendations` — `category`, `evidence_level` (`metric_verified` | `billing_only`), `estimated_monthly_savings`, `confidence_score`, `explanation_json`, `manual_steps_json`, `status`, unique `fingerprint`.
- `savings_ledger` — records `accepted` and `realized` monthly savings over time.

### 1.5 Budgets, Alerts, Notifications, Reports & Simulations
- `budgets` — scoped monthly limits (`org`, `provider`, `account`, `service`, `team`, `project`), `thresholds_pct` JSON (`[50,75,90,100]`).
- `budget_alerts` — `UNIQUE(budget_id, billing_month, threshold_pct, alert_type)` prevents duplicate alert spam.
- `notifications` — in-app alert inbox with `is_read`, `severity`, `link_path`.
- `reports` — metadata + `storage_key` for generated PDF/CSV exports.
- `simulation_scenarios` — saved deterministic What-If cost simulation configs and outputs.

## 2. Row-Level Security Pattern
```sql
ALTER TABLE <table> ENABLE ROW LEVEL SECURITY;
ALTER TABLE <table> FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_<table> ON <table>
    USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
```
Every authenticated API request and Celery task executes:
```sql
SELECT set_config('app.current_org_id', :org_id, true);
```
inside its transaction using the restricted non-superuser role defined in `infra/docker/postgres/init-rls-role.sql`.
