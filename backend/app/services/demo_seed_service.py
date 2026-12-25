from __future__ import annotations

import hashlib
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    BillingImportJob,
    CloudAccount,
    CostRecord,
    Project,
    ResourceInventory,
    ResourceMetric,
    Team,
)
from app.schemas.billing import DemoResetResponse, DemoSeedResponse
from app.services.audit_service import record_audit_event

DEMO_DAYS = 180

# (provider, service, category, region, base_daily_usd, usage_type, unit)
DEMO_SERVICES = [
    ("aws", "Amazon EC2", "compute", "us-east-1", 118.0, "BoxUsage:m6i.large", "Hrs"),
    ("aws", "Amazon RDS", "database", "us-east-1", 56.0, "InstanceUsage:db.r6g.large", "Hrs"),
    ("aws", "Amazon S3", "storage", "us-east-1", 24.0, "TimedStorage-ByteHrs", "GB-Mo"),
    ("aws", "Amazon EBS", "storage", "us-east-1", 19.0, "EBS:VolumeUsage.gp2", "GB-Mo"),
    ("aws", "Amazon VPC", "network", "us-east-1", 14.0, "NatGateway-Bytes", "GB"),
    ("aws", "AWS Lambda", "compute", "ap-south-1", 9.5, "Lambda-GB-Second", "GB-Sec"),
    ("aws", "Amazon EKS", "compute", "us-west-2", 26.0, "AmazonEKS-Hours", "Hrs"),
    ("azure", "Azure Virtual Machines", "compute", "eastus", 48.0, "D4s_v5", "Hrs"),
    ("azure", "Azure SQL Database", "database", "eastus", 29.0, "GP_Gen5_4", "vCore-Hr"),
    ("azure", "Azure Blob Storage", "storage", "westus2", 11.0, "Hot-LRS", "GB-Mo"),
    ("gcp", "Google Compute Engine", "compute", "us-central1", 34.0, "n2-standard-4", "Hrs"),
    ("gcp", "BigQuery", "analytics", "us-central1", 22.0, "Analysis", "TB"),
]

DEMO_TEAMS = [
    ("Platform", "CC-100"),
    ("Backend", "CC-200"),
    ("Data/ML", "CC-300"),
    ("Frontend", "CC-400"),
    ("Security", "CC-500"),
]

DEMO_PROJECTS = [
    ("Core API", "Backend", "prod"),
    ("Event Bus", "Platform", "prod"),
    ("Analytics Lake", "Data/ML", "prod"),
    ("Model Training", "Data/ML", "dev"),
    ("Web Portal", "Frontend", "prod"),
    ("Staging Env", "Platform", "staging"),
    ("SIEM Pipeline", "Security", "prod"),
    ("Legacy Infra", "Platform", "staging"),
]


def _demo_hash(org_id: UUID, key: str) -> str:
    return hashlib.sha256(f"{org_id}|demo|{key}".encode()).hexdigest()


def seed_demo_dataset(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    ip_address: str | None = None,
) -> DemoSeedResponse:
    """Populate an isolated 180-day synthetic multi-cloud dataset tagged is_demo=True."""
    rng = random.Random(42)
    today = date.today()
    date_start = today - timedelta(days=DEMO_DAYS - 1)

    job = BillingImportJob(
        org_id=org_id,
        uploaded_by=user_id,
        source_type="synthetic_demo",
        file_name="cloudguard-synthetic-180d.generator",
        status="processing",
        started_at=datetime.now(UTC),
    )
    db.add(job)
    db.flush()

    # 1. Demo Cloud Accounts
    acct_specs = [
        ("aws", "AWS Demo Sandbox", "000000000001"),
        ("azure", "Azure Demo Subscription", "sub-demo-0001"),
        ("gcp", "GCP Demo Project", "cg-demo-project"),
    ]
    accounts: dict[str, CloudAccount] = {}
    for prov, name, ext_id in acct_specs:
        existing = db.scalar(
            select(CloudAccount).where(
                CloudAccount.org_id == org_id,
                CloudAccount.provider == prov,
                CloudAccount.external_account_id == ext_id,
            )
        )
        if existing is None:
            existing = CloudAccount(
                org_id=org_id,
                provider=prov,
                display_name=name,
                external_account_id=ext_id,
                auth_mode="synthetic_demo",
                is_read_only_verified=True,
                has_telemetry_access=True,
                is_demo=True,
                status="active",
                last_sync_at=datetime.now(UTC),
            )
            db.add(existing)
            db.flush()
        accounts[prov] = existing

    # 2. Teams & Projects
    team_map: dict[str, Team] = {}
    for t_name, cc in DEMO_TEAMS:
        t = db.scalar(
            select(Team).where(Team.org_id == org_id, func.lower(Team.name) == t_name.lower())
        )
        if t is None:
            t = Team(org_id=org_id, name=t_name, cost_center_code=cc)
            db.add(t)
            db.flush()
        team_map[t_name] = t

    proj_list: list[Project] = []
    for p_name, t_name, env in DEMO_PROJECTS:
        p = db.scalar(
            select(Project).where(
                Project.org_id == org_id, func.lower(Project.name) == p_name.lower()
            )
        )
        if p is None:
            p = Project(org_id=org_id, team_id=team_map[t_name].id, name=p_name, environment=env)
            db.add(p)
            db.flush()
        proj_list.append(p)

    # 3. Billing Records (180 days x 12 services, with seasonality, growth & 4 anomalies)
    existing_hashes = set(
        db.scalars(
            select(CostRecord.row_hash).where(
                CostRecord.org_id == org_id, CostRecord.is_demo.is_(True)
            )
        ).all()
    )
    anomaly_days = {
        DEMO_DAYS - 42: ("Amazon EC2", 3.4),      # runaway GPU test
        DEMO_DAYS - 27: ("Amazon VPC", 6.2),      # NAT gateway spike
        DEMO_DAYS - 15: ("BigQuery", 4.8),        # unoptimized full-table scan
        DEMO_DAYS - 6: ("Amazon RDS", 2.9),       # storage/IOPS burst
    }

    inserted_records = 0
    for day_idx in range(DEMO_DAYS):
        d = date_start + timedelta(days=day_idx)
        weekend_factor = 0.84 if d.weekday() >= 5 else 1.0
        growth_factor = 1.0 + (day_idx / DEMO_DAYS) * 0.24  # ~4%/month organic growth

        for s_idx, (prov, svc, cat, region, base, usage_type, unit) in enumerate(DEMO_SERVICES):
            r_hash = _demo_hash(org_id, f"{d.isoformat()}|{prov}|{svc}|{region}")
            if r_hash in existing_hashes:
                continue

            noise = rng.uniform(0.92, 1.09)
            mult = 1.0
            if day_idx in anomaly_days and anomaly_days[day_idx][0] == svc:
                mult = anomaly_days[day_idx][1]

            daily_cost = round(base * weekend_factor * growth_factor * noise * mult, 4)
            eff_cost = round(daily_cost * (0.89 if prov == "aws" and cat == "compute" else 1.0), 4)
            proj = proj_list[(s_idx + (day_idx % 2)) % len(proj_list)] if s_idx < 10 else None
            team_id = proj.team_id if proj else None

            db.add(
                CostRecord(
                    org_id=org_id,
                    cloud_account_id=accounts[prov].id,
                    import_job_id=job.id,
                    team_id=team_id,
                    project_id=proj.id if proj else None,
                    usage_date=d,
                    billing_period_start=d.replace(day=1),
                    provider=prov,
                    service_name=svc,
                    service_category=cat,
                    region=region,
                    resource_id=f"{prov}-res-{s_idx + 1:02d}",
                    usage_type=usage_type,
                    charge_category="usage",
                    usage_quantity=Decimal(str(round(daily_cost * 1.4, 2))),
                    usage_unit=unit,
                    billed_cost=Decimal(str(daily_cost)),
                    effective_cost=Decimal(str(eff_cost)),
                    currency="USD",
                    tags_json={
                        "synthetic": True,
                        "environment": proj.environment if proj else "shared",
                    },
                    data_source="synthetic_demo",
                    is_demo=True,
                    row_hash=r_hash,
                )
            )
            inserted_records += 1

    # 4. Demo Resource Inventory & 30-day CloudWatch-like Telemetry (for Phase 10!)
    existing_inv = set(
        db.scalars(
            select(ResourceInventory.resource_id).where(
                ResourceInventory.org_id == org_id, ResourceInventory.is_demo.is_(True)
            )
        ).all()
    )
    inv_inserted = 0
    metrics_inserted = 0
    now = datetime.now(UTC)

    ec2_specs = [
        ("i-demo-under-01", "api-worker-dev-1", "m6i.xlarge", "us-east-1", 4.5, 8.2),
        ("i-demo-under-02", "batch-old-staging", "c6i.2xlarge", "us-east-1", 3.1, 6.4),
        ("i-demo-under-03", "report-runner-01", "m5.large", "us-west-2", 6.2, 9.1),
        ("i-demo-healthy-01", "core-api-prod-1", "m6i.large", "us-east-1", 58.0, 81.0),
        ("i-demo-healthy-02", "core-api-prod-2", "m6i.large", "us-east-1", 62.0, 85.0),
    ]
    for rid, rname, itype, region, cpu_low, cpu_p95 in ec2_specs:
        if rid in existing_inv:
            continue
        inv = ResourceInventory(
            org_id=org_id,
            cloud_account_id=accounts["aws"].id,
            provider="aws",
            resource_id=rid,
            resource_type="ec2_instance",
            resource_name=rname,
            region=region,
            instance_type=itype,
            state="running",
            metadata_json={"synthetic": True},
            data_source="synthetic_demo",
            is_demo=True,
            last_observed_at=now,
        )
        db.add(inv)
        db.flush()
        inv_inserted += 1

        for md in range(30):
            mdate = today - timedelta(days=29 - md)
            avg = round(rng.uniform(cpu_low * 0.8, cpu_low * 1.25), 2)
            p95 = round(rng.uniform(cpu_p95 * 0.85, min(99.0, cpu_p95 * 1.1)), 2)
            db.add(
                ResourceMetric(
                    org_id=org_id,
                    resource_inventory_id=inv.id,
                    metric_date=mdate,
                    cpu_avg_pct=Decimal(str(avg)),
                    cpu_p95_pct=Decimal(str(p95)),
                    cpu_max_pct=Decimal(str(min(100.0, p95 + rng.uniform(1.0, 6.0)))),
                    network_in_mb=Decimal(str(round(rng.uniform(40, 280), 2))),
                    network_out_mb=Decimal(str(round(rng.uniform(20, 190), 2))),
                    data_source="synthetic_demo",
                    is_demo=True,
                )
            )
            metrics_inserted += 1

    ebs_specs = [
        ("vol-demo-orphan-01", "legacy-backup-vol", 500, "available", 24),
        ("vol-demo-orphan-02", "old-analytics-scratch", 250, "available", 14),
        ("vol-demo-orphan-03", "staging-snapshot-disk", 120, "available", 9),
        ("vol-demo-attached-01", "core-api-root", 100, "in-use", 0),
    ]
    for rid, rname, size_gb, state, detached_days in ebs_specs:
        if rid in existing_inv:
            continue
        db.add(
            ResourceInventory(
                org_id=org_id,
                cloud_account_id=accounts["aws"].id,
                provider="aws",
                resource_id=rid,
                resource_type="ebs_volume",
                resource_name=rname,
                region="us-east-1",
                state=state,
                size_gb=size_gb,
                detached_since=now - timedelta(days=detached_days) if detached_days > 0 else None,
                metadata_json={"volume_type": "gp2", "synthetic": True},
                data_source="synthetic_demo",
                is_demo=True,
                last_observed_at=now,
            )
        )
        inv_inserted += 1

    job.total_rows = inserted_records
    job.inserted_rows = inserted_records
    job.status = "completed"
    job.completed_at = datetime.now(UTC)

    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="demo.seeded",
        entity_type="billing_import_job",
        entity_id=job.id,
        metadata={
            "cost_records": inserted_records,
            "inventory": inv_inserted,
            "metrics": metrics_inserted,
        },
        ip_address=ip_address,
    )
    db.commit()

    return DemoSeedResponse(
        job_id=job.id,
        cost_records_inserted=inserted_records,
        inventory_items_inserted=inv_inserted,
        metrics_rows_inserted=metrics_inserted,
        date_start=date_start,
        date_end=today,
        message=(
            f"Seeded {inserted_records} synthetic billing rows, {inv_inserted} inventory items, "
            f"and {metrics_inserted} metric points (strictly tagged is_demo=true)."
        ),
    )


def reset_demo_dataset(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    ip_address: str | None = None,
) -> DemoResetResponse:
    """Purge strictly synthetic demo records without touching real data."""
    del_metrics = (
        db.execute(
            delete(ResourceMetric).where(
                ResourceMetric.org_id == org_id, ResourceMetric.is_demo.is_(True)
            )
        ).rowcount
        or 0
    )
    del_inv = (
        db.execute(
            delete(ResourceInventory).where(
                ResourceInventory.org_id == org_id, ResourceInventory.is_demo.is_(True)
            )
        ).rowcount
        or 0
    )
    del_costs = (
        db.execute(
            delete(CostRecord).where(CostRecord.org_id == org_id, CostRecord.is_demo.is_(True))
        ).rowcount
        or 0
    )
    del_accts = (
        db.execute(
            delete(CloudAccount).where(
                CloudAccount.org_id == org_id, CloudAccount.is_demo.is_(True)
            )
        ).rowcount
        or 0
    )
    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="demo.reset",
        entity_type="organization",
        entity_id=org_id,
        metadata={"deleted_costs": del_costs, "deleted_inventory": del_inv},
        ip_address=ip_address,
    )
    db.commit()
    return DemoResetResponse(
        deleted_cost_records=del_costs,
        deleted_inventory_items=del_inv,
        deleted_metrics_rows=del_metrics,
        deleted_demo_accounts=del_accts,
        message="All synthetic demo records purged. Real billing records were untouched.",
    )
