# CLOUDGUARD — REST API Specification

**Base URL:** `/api/v1`  
**Auth Header:** `Authorization: Bearer <access_jwt>` (plus `HttpOnly` refresh cookie for `/auth/refresh`)  
**Common Scope Parameter:** `?dataset_scope=real|demo` (strictly separates real vs. synthetic demo datasets)  
**RBAC Legend:** `A` = Admin, `F` = Finance Manager, `V` = Viewer, `P` = Public  

## Error Envelope
```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "Budget not found.",
    "details": {},
    "request_id": "req_01J..."
  }
}
```

## Endpoint Groups
| Domain | Endpoints | Roles |
| :--- | :--- | :--- |
| **Health** | `GET /health/live`, `GET /health/ready` | P |
| **Auth & Profile** | `POST /auth/signup`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `PATCH /profile`, `POST /profile/change-password` | P / A,F,V |
| **Org & RBAC** | `GET /org`, `PATCH /org` (A), `GET/POST/PATCH/DELETE /org/members` (A), `GET /audit-logs` (A) | A (read org: all) |
| **Teams & Projects** | `GET /teams`, `POST/PATCH/DELETE /teams` (A,F), `GET /projects`, `POST/PATCH/DELETE /projects` (A,F) | A,F,V / A,F |
| **Dashboard** | `GET /dashboard/summary`, `GET /dashboard/spend-trend`, `GET /dashboard/breakdown` | A,F,V |
| **Cloud Accounts** | `GET /cloud-accounts`, `POST/PATCH/DELETE /cloud-accounts`, `POST /cloud-accounts/{id}/verify`, `POST /cloud-accounts/{id}/sync` | read: all; write: A |
| **Imports & Demo** | `POST /imports/csv/preview`, `POST /imports/csv`, `GET /imports`, `GET /imports/{job_id}`, `POST /demo/seed`, `DELETE /demo/reset` (A) | A,F (read: all) |
| **Analytics** | `GET /analytics/timeseries`, `GET /analytics/breakdown`, `GET /analytics/movers`, `GET /analytics/allocation`, `GET /analytics/multi-cloud`, `GET /analytics/records` | A,F,V |
| **Anomalies** | `GET /anomalies`, `GET /anomalies/{id}`, `PATCH /anomalies/{id}` (A,F), `POST /anomalies/detect` (A,F) | A,F,V / A,F |
| **Forecasting** | `GET /forecasts`, `GET /forecasts/models`, `POST /forecasts/train` (A,F) | A,F,V / A,F |
| **Recommendations** | `GET /recommendations`, `GET /recommendations/{id}`, `PATCH /recommendations/{id}` (A,F), `POST /recommendations/analyze` (A,F), `GET /savings/summary` | A,F,V / A,F |
| **Budgets** | `GET /budgets`, `POST/PATCH/DELETE /budgets` (A,F), `GET /budgets/{id}/alerts` | A,F,V / A,F |
| **Notifications** | `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all` | A,F,V |
| **Reports** | `GET /reports`, `POST /reports` (A,F), `GET /reports/{id}/download`, `DELETE /reports/{id}` (A,F) | A,F,V / A,F |
| **Simulations** | `GET /simulations`, `POST /simulations/run`, `DELETE /simulations/{id}` (A,F) | A,F,V / A,F |

Interactive OpenAPI / Swagger UI will be served automatically at `/docs` during development once Phase 4 is implemented.
