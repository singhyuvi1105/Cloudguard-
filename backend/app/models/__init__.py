from app.models.base import Base
from app.models.billing import CostRecord, ResourceInventory, ResourceMetric
from app.models.cloud import BillingImportJob, CloudAccount, Project, Team
from app.models.governance import (
    Budget,
    BudgetAlert,
    Notification,
    Report,
    SimulationScenario,
)
from app.models.identity import (
    AuditLog,
    Organization,
    OrgMembership,
    RefreshToken,
    User,
)
from app.models.intelligence import (
    Anomaly,
    Forecast,
    MLModelRun,
    Recommendation,
    SavingsLedger,
)

TENANT_SCOPED_TABLES = [
    "org_memberships",
    "refresh_tokens",
    "audit_logs",
    "teams",
    "projects",
    "cloud_accounts",
    "billing_import_jobs",
    "cost_records",
    "resource_inventory",
    "resource_metrics",
    "ml_model_runs",
    "anomalies",
    "forecasts",
    "recommendations",
    "savings_ledger",
    "budgets",
    "budget_alerts",
    "notifications",
    "reports",
    "simulation_scenarios",
]

__all__ = [
    "Base",
    "TENANT_SCOPED_TABLES",
    "Organization",
    "User",
    "OrgMembership",
    "RefreshToken",
    "AuditLog",
    "Team",
    "Project",
    "CloudAccount",
    "BillingImportJob",
    "CostRecord",
    "ResourceInventory",
    "ResourceMetric",
    "MLModelRun",
    "Anomaly",
    "Forecast",
    "Recommendation",
    "SavingsLedger",
    "Budget",
    "BudgetAlert",
    "Notification",
    "Report",
    "SimulationScenario",
]
