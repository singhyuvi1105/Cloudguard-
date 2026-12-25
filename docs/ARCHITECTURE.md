# CLOUDGUARD — System Architecture & ADRs

## 1. High-Level Architecture

```mermaid
flowchart TB
    User["User Browser (Desktop / Mobile)"]
    FE["Next.js Frontend (App Router, TS, Tailwind, shadcn/ui, Recharts)"]
    API["FastAPI Backend (/api/v1, Pydantic v2, RBAC)"]
    AUTH["Auth & Tenant Context (JWT + Rotating Refresh + RLS)"]
    REDIS["Redis 7 (Celery Broker, Cache, Rate Limiter)"]
    WORKER["Celery Worker & Beat (Ingestion, ML, Alerts, PDF/CSV, AWS Sync)"]
    PG["PostgreSQL 16 (FOCUS-Inspired Schema + RLS)"]
    STORE["Storage Abstraction (Local Disk / S3-R2 Compatible)"]
    ML["AI/ML Engine (Pandas, NumPy, Scikit-learn)"]

    subgraph Providers["Cloud Provider Adapter Layer (Read-Only)"]
        AWS["AWS Adapter (boto3: CE, EC2 Describe, CloudWatch)"]
        AZ["Azure Adapter Interface (Planned)"]
        GCP["GCP Adapter Interface (Planned)"]
    end

    User --> FE
    FE -->|HTTPS JSON + HttpOnly Cookie| API
    API --> AUTH
    AUTH --> PG
    API --> REDIS
    API --> STORE
    REDIS --> WORKER
    WORKER --> PG
    WORKER --> ML
    WORKER --> STORE
    WORKER --> AWS
    WORKER -.-> AZ
    WORKER -.-> GCP
```

## 2. Backend Layer Boundaries
- `app/api/v1/endpoints/`: HTTP parsing, auth/RBAC dependencies, DTO validation.
- `app/services/`: Business logic, orchestration, audit logging, storage, ReportLab PDF rendering.
- `app/repositories/`: Tenant-scoped SQLAlchemy 2.0 queries enforcing `org_id` and `is_demo` separation.
- `app/providers/`: Hexagonal `CloudProviderAdapter` abstract protocol (`aws_adapter.py` implemented; `azure_adapter.py` and `gcp_adapter.py` explicit planned stubs).
- `app/ml/`: Pure, DB-agnostic Pandas/NumPy/Scikit-learn pipelines for anomaly detection, walk-forward forecasting, and explainability.
- `app/workers/`: Celery tasks executing asynchronous heavy work outside request lifecycles.

## 3. Architecture Decision Records (ADRs)

### ADR-001: Monorepo Layout
**Decision:** Single Git repository containing `backend/`, `frontend/`, `infra/`, `docs/`, and `sample_data/`.  
**Rationale:** Atomic commits across API/UI contracts, unified CI workflows, simple setup for B.Tech demonstration and grading.

### ADR-002: Shared-Schema Multi-Tenancy with PostgreSQL RLS
**Decision:** Shared database and schema with mandatory `org_id` FK on every tenant table, enforced by both repository predicates and PostgreSQL Row-Level Security (`app.current_org_id`) using a non-superuser app role (`cloudguard_app`).  
**Rationale:** Zero schema-per-tenant migration sprawl while guaranteeing defense-in-depth against accidental missing `WHERE org_id` bugs.

### ADR-003: ReportLab for Executive PDF Generation
**Decision:** Use pure-Python **ReportLab** instead of WeasyPrint.  
**Rationale:** Eliminates fragile Cairo/Pango/GTK native library setup on Windows local development while producing crisp, deterministic, zero-SSRF enterprise PDFs with vector tables and embedded summary charts.

### ADR-004: Lightweight Scikit-learn ML Stack
**Decision:** Standardize on **Pandas, NumPy, and Scikit-learn** (`Seasonal Naive`, `Ridge`, `HistGradientBoostingRegressor`, `IsolationForest`). Avoid Prophet/PyTorch.  
**Rationale:** Fast deterministic builds on Windows/Docker, low memory footprint for free-tier hosting, and clean mathematical explainability.

### ADR-005: Access JWT in Memory + Rotating HttpOnly Refresh Cookie
**Decision:** Issue 15-minute access JWT held only in client memory, paired with a 7-day SHA-256-hashed rotating refresh token stored in an `HttpOnly; SameSite=Lax` cookie with family reuse detection.  
**Rationale:** Protects tokens from XSS extraction (`localStorage`) while enabling smooth silent session renewal.

### ADR-006: Read-Only AWS Integration Modes
**Decision:** Default to **STS AssumeRole + cryptographically random External ID** (confused-deputy mitigation). Support Fernet-encrypted read-only IAM access keys as an optional fallback for student/sandbox AWS accounts.  
**Rationale:** Reflects enterprise AWS best practices while staying accessible for personal B.Tech lab demos.

### ADR-007: Strict Real vs. Synthetic Data Isolation
**Decision:** Every analytical/fact row includes `data_source` and `is_demo`. All API queries require explicit `dataset_scope` (`real` | `demo`). Mixing is prohibited.  
**Rationale:** Ensures demo datasets never pollute real organizational billing analytics or ML model metrics.

## 4. Environment & Deployment Topology
- **Local Dev:** Windows + VS Code + Docker Compose (PostgreSQL 16, Redis 7) or local Python/Node processes.
- **Free/Low-Cost Production Mapping:** Frontend → Vercel Hobby; Postgres → Neon/Supabase; Redis → Upstash; Storage → Cloudflare R2 (10 GB free); Backend/Worker → Render/Fly.io/Railway.
