# CLOUDGUARD — Intelligent Cloud Cost Optimization & FinOps Platform

> **Status:** All 14 Phases Complete — Production-Structured, Tested & GitHub-Ready.

CLOUDGUARD is a multi-tenant, enterprise-grade Cloud Cost Optimization & FinOps platform built as a B.Tech final-year major project.

## Core Engineering & FinOps Integrity Guarantees
- **Strictly Read-Only Cloud Posture:** Never modifies, stops, resizes, or deletes cloud infrastructure (`infra/aws/cloudguard-readonly-policy.json`).
- **Evidence-Based Optimization:** Never claims a resource is "idle" from billing data alone (`metric_verified` vs. `billing_only`).
- **Strict Real vs. Synthetic Isolation:** Every fact/ML row tracks `data_source` and `is_demo`; real and demo views never silently mix.
- **Honest, Leakage-Free AI/ML:** Chronological holdout splits (`train_end < test_start`), `Seasonal Naive` baseline benchmark, empirical 80/95% residual intervals, and hybrid MAD + Isolation Forest anomaly detection.
- **Defense-in-Depth Multi-Tenancy:** Application `org_id` predicates + PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` on all 20 tenant-scoped tables under non-superuser `cloudguard_app` role).

## Tech Stack
- **Frontend:** Next.js 15 (App Router, Turbopack), TypeScript (`strict: true`), Tailwind CSS, Radix/shadcn UI primitives, Recharts, Vitest
- **Backend:** Python 3.12/3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, ReportLab, boto3
- **Database & Async:** PostgreSQL 16 (RLS), Redis 7, Celery
- **AI/ML:** Pandas, NumPy, Scikit-learn (`IsolationForest`, `Ridge`, `HistGradientBoostingRegressor`)
- **DevOps:** Docker, Docker Compose, GitHub Actions CI (`backend-ci.yml`, `frontend-ci.yml`, `docker-build.yml`)

## Quick Start (Windows PowerShell — Local Dev)

### Option A: Full Stack with Docker Desktop
```powershell
cd C:\Users\User\.gemini\antigravity\scratch\cloudguard
Copy-Item .env.example .env
# Edit .env with generated secrets (see docs/SECURITY.md)
docker compose up --build -d
```
- Frontend: `http://localhost:3000`
- Backend API & Swagger UI: `http://127.0.0.1:8000/docs`

### Option B: Without Docker (Quick Local Run using SQLite Dev File)
```powershell
# Generate .env secrets
cd C:\Users\User\.gemini\antigravity\scratch\cloudguard\backend
.\.venv\Scripts\python.exe -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print('CREDENTIALS_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"

# Terminal 1 — Backend
$env:DATABASE_URL="sqlite:///./cloudguard_dev.db"
.\.venv\Scripts\alembic.exe -x db_url=sqlite:///./cloudguard_dev.db upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Frontend
cd C:\Users\User\.gemini\antigravity\scratch\cloudguard\frontend
npm run dev
```

## Running Verification Suites (PowerShell)
```powershell
# Backend lint + tests (Phases 4–12)
cd C:\Users\User\.gemini\antigravity\scratch\cloudguard\backend
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\pytest.exe

# Frontend checks + production build
cd C:\Users\User\.gemini\antigravity\scratch\cloudguard\frontend
npm run typecheck; npm run lint; npm run test; npm run build
```

## Free / Low-Cost Production Deployment
| Layer | Recommended Service |
| :--- | :--- |
| Frontend (Next.js) | Vercel Hobby (free) |
| Backend API (FastAPI) | Render / Fly.io (free/low-cost) |
| PostgreSQL 16 + RLS | Neon or Supabase (free tier) |
| Redis 7 | Upstash Redis (free tier) |
| Object Storage | Cloudflare R2 (10 GB free) |

## Documentation
- [SRS](docs/SRS.md)
- [Architecture & ADRs](docs/ARCHITECTURE.md)
- [Database Schema & RLS](docs/DATABASE_SCHEMA.md)
- [REST API Specification](docs/API.md)
- [AI/ML Methodology](docs/ML_METHODOLOGY.md)
- [Security & Threat Model](docs/SECURITY.md)
- [B.Tech Demo & Viva Script](docs/DEMO_SCRIPT.md)
