from __future__ import annotations

import csv
import hashlib
import io
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import BillingImportJob, CostRecord, Project, Team
from app.schemas.billing import CsvPreviewResponse
from app.services.audit_service import record_audit_event

ALLOWED_PROVIDERS = {"aws", "azure", "gcp"}
REQUIRED_FIELDS = ("usage_date", "provider", "service_name", "billed_cost")
MAX_ERROR_SAMPLES = 50

# Canonical field -> accepted lowercase header aliases (including AWS CUR-like names)
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "usage_date": ("usage_date", "date", "lineitem/usagestartdate", "billing_date"),
    "provider": ("provider", "cloud_provider", "cloud"),
    "account_id": ("account_id", "lineitem/usageaccountid", "linked_account_id"),
    "service_name": ("service_name", "service", "lineitem/productcode", "product_name"),
    "service_category": ("service_category", "category"),
    "region": ("region", "product/region", "availability_zone"),
    "resource_id": ("resource_id", "lineitem/resourceid"),
    "usage_type": ("usage_type", "lineitem/usagetype"),
    "charge_category": ("charge_category", "lineitem/lineitemtype"),
    "usage_quantity": ("usage_quantity", "lineitem/usageamount"),
    "usage_unit": ("usage_unit", "pricing/unit"),
    "billed_cost": ("billed_cost", "cost", "lineitem/unblendedcost", "unblended_cost"),
    "effective_cost": ("effective_cost", "lineitem/blendedcost", "amortized_cost"),
    "currency": ("currency", "lineitem/currencycode"),
    "team": ("team", "team_name", "tag:team"),
    "project": ("project", "project_name", "tag:project"),
    "environment": ("environment", "env", "tag:environment"),
}

SERVICE_CATEGORY_GUESS = {
    "ec2": "compute",
    "lambda": "compute",
    "eks": "compute",
    "virtual machines": "compute",
    "compute engine": "compute",
    "s3": "storage",
    "ebs": "storage",
    "blob": "storage",
    "rds": "database",
    "sql": "database",
    "dynamodb": "database",
    "vpc": "network",
    "nat": "network",
    "cloudfront": "network",
    "bigquery": "analytics",
    "athena": "analytics",
    "sagemaker": "ai_ml",
}


def _infer_category(service_name: str, provided: str | None) -> str:
    if provided and provided.strip():
        return provided.strip().lower()[:48]
    lower = service_name.lower()
    for key, cat in SERVICE_CATEGORY_GUESS.items():
        if key in lower:
            return cat
    return "other"


def _build_column_map(headers: list[str]) -> dict[str, str]:
    normalized = {h.strip().lower(): h for h in headers if h and h.strip()}
    mapped: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapped[canonical] = normalized[alias]
                break
    return mapped


def _decode_csv_bytes(raw_bytes: bytes, max_mb: int) -> str:
    max_bytes = max_mb * 1024 * 1024
    if len(raw_bytes) == 0:
        raise AppError("EMPTY_FILE", "Uploaded CSV file is empty.", status_code=400)
    if len(raw_bytes) > max_bytes:
        raise AppError(
            "FILE_TOO_LARGE",
            f"CSV exceeds maximum allowed size of {max_mb} MB.",
            status_code=413,
        )
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(
            "INVALID_ENCODING",
            "CSV file must be UTF-8 encoded.",
            status_code=400,
        ) from exc


def preview_billing_csv(file_name: str, raw_bytes: bytes, max_mb: int = 25) -> CsvPreviewResponse:
    text = _decode_csv_bytes(raw_bytes, max_mb)
    reader = csv.DictReader(io.StringIO(text))
    headers = list(reader.fieldnames or [])
    mapped = _build_column_map(headers)
    missing = [req for req in REQUIRED_FIELDS if req not in mapped]

    sample_rows: list[dict[str, str]] = []
    for idx, row in enumerate(reader):
        if idx >= 5:
            break
        sample_rows.append({str(k): str(v or "") for k, v in row.items() if k is not None})

    return CsvPreviewResponse(
        file_name=file_name,
        total_rows_sampled=len(sample_rows),
        detected_columns=headers,
        missing_required_columns=missing,
        mapped_columns=mapped,
        sample_rows=sample_rows,
        can_import=len(missing) == 0,
    )


def _parse_iso_date(raw: str) -> date:
    cleaned = raw.strip()
    if "T" in cleaned:
        cleaned = cleaned.split("T", 1)[0]
    return date.fromisoformat(cleaned)


def _parse_decimal(raw: str, field_name: str) -> Decimal:
    cleaned = raw.strip().replace(",", "")
    if not cleaned:
        raise ValueError(f"Missing numeric value for {field_name}")
    try:
        val = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric value '{raw}' for {field_name}") from exc
    if not val.is_finite():
        raise ValueError(f"Non-finite value for {field_name}")
    return val


def _is_formula_like(value: str) -> bool:
    stripped = value.lstrip()
    return bool(stripped) and stripped[0] in ("=", "@")


def _compute_row_hash(
    org_id: UUID,
    usage_date: date,
    provider: str,
    account_id: str,
    service_name: str,
    region: str,
    resource_id: str,
    usage_type: str,
    billed_cost: Decimal,
    data_source: str,
) -> str:
    payload = "|".join(
        [
            str(org_id),
            usage_date.isoformat(),
            provider,
            account_id,
            service_name,
            region,
            resource_id,
            usage_type,
            f"{billed_cost:.6f}",
            data_source,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _get_or_create_team(
    db: Session, org_id: UUID, name: str, cache: dict[str, UUID]
) -> UUID | None:
    cleaned = name.strip()
    if not cleaned or _is_formula_like(cleaned):
        return None
    key = cleaned.lower()
    if key in cache:
        return cache[key]
    existing = db.scalar(
        select(Team).where(Team.org_id == org_id, func.lower(Team.name) == key)
    )
    if existing is None:
        existing = Team(org_id=org_id, name=cleaned[:100])
        db.add(existing)
        db.flush()
    cache[key] = existing.id
    return existing.id


def _get_or_create_project(
    db: Session,
    org_id: UUID,
    name: str,
    team_id: UUID | None,
    environment: str,
    cache: dict[str, UUID],
) -> UUID | None:
    cleaned = name.strip()
    if not cleaned or _is_formula_like(cleaned):
        return None
    key = cleaned.lower()
    if key in cache:
        return cache[key]
    existing = db.scalar(
        select(Project).where(Project.org_id == org_id, func.lower(Project.name) == key)
    )
    if existing is None:
        env = environment.strip().lower()
        if env not in ("prod", "staging", "dev", "shared"):
            env = "prod"
        existing = Project(org_id=org_id, team_id=team_id, name=cleaned[:120], environment=env)
        db.add(existing)
        db.flush()
    cache[key] = existing.id
    return existing.id


def ingest_billing_csv(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    file_name: str,
    raw_bytes: bytes,
    max_mb: int = 25,
    ip_address: str | None = None,
) -> BillingImportJob:
    text = _decode_csv_bytes(raw_bytes, max_mb)
    reader = csv.DictReader(io.StringIO(text))
    headers = list(reader.fieldnames or [])
    mapped = _build_column_map(headers)
    missing = [req for req in REQUIRED_FIELDS if req not in mapped]
    if missing:
        raise AppError(
            "MISSING_REQUIRED_COLUMNS",
            f"CSV is missing required column(s): {', '.join(missing)}.",
            status_code=400,
            details={"missing": missing, "detected": headers},
        )

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    job = BillingImportJob(
        org_id=org_id,
        uploaded_by=user_id,
        source_type="csv_import",
        file_name=file_name[:255],
        file_sha256=sha256,
        status="processing",
        started_at=datetime.now(UTC),
    )
    db.add(job)
    db.flush()

    existing_hashes: set[str] = set(
        db.scalars(select(CostRecord.row_hash).where(CostRecord.org_id == org_id)).all()
    )
    seen_in_file: set[str] = set()
    team_cache: dict[str, UUID] = {}
    project_cache: dict[str, UUID] = {}
    errors: list[dict[str, Any]] = []
    total_rows = 0
    inserted = 0
    skipped = 0

    def _get(row: dict[str | None, str | None], field: str, default: str = "") -> str:
        col = mapped.get(field)
        if not col:
            return default
        return str(row.get(col) or "").strip()

    for line_no, row in enumerate(reader, start=2):
        total_rows += 1
        try:
            usage_date = _parse_iso_date(_get(row, "usage_date"))
            provider = _get(row, "provider").lower()
            if provider not in ALLOWED_PROVIDERS:
                raise ValueError(f"Unsupported provider '{provider}' (expected aws, azure, gcp)")

            service_name = _get(row, "service_name")
            if not service_name or _is_formula_like(service_name):
                raise ValueError("Invalid or potentially unsafe service_name value")

            billed_cost = _parse_decimal(_get(row, "billed_cost"), "billed_cost")
            eff_raw = _get(row, "effective_cost")
            effective_cost = (
                _parse_decimal(eff_raw, "effective_cost") if eff_raw else billed_cost
            )

            qty_raw = _get(row, "usage_quantity")
            usage_qty = _parse_decimal(qty_raw, "usage_quantity") if qty_raw else None

            account_id = _get(row, "account_id")
            region = _get(row, "region", "global") or "global"
            resource_id = _get(row, "resource_id") or None
            usage_type = _get(row, "usage_type") or None
            charge_cat = _get(row, "charge_category", "usage").lower() or "usage"
            currency = (_get(row, "currency", "USD") or "USD").upper()[:3]
            team_name = _get(row, "team")
            project_name = _get(row, "project")
            env = _get(row, "environment", "prod")

            if any(_is_formula_like(v) for v in (team_name, project_name, region)):
                raise ValueError("Formula-like string rejected for security")

            row_hash = _compute_row_hash(
                org_id,
                usage_date,
                provider,
                account_id,
                service_name,
                region,
                resource_id or "",
                usage_type or "",
                billed_cost,
                "csv_import",
            )
            if row_hash in existing_hashes or row_hash in seen_in_file:
                skipped += 1
                continue

            team_id = _get_or_create_team(db, org_id, team_name, team_cache) if team_name else None
            project_id = (
                _get_or_create_project(db, org_id, project_name, team_id, env, project_cache)
                if project_name
                else None
            )

            tags: dict[str, str] = {}
            if team_name:
                tags["team"] = team_name
            if project_name:
                tags["project"] = project_name
            if env:
                tags["environment"] = env

            record = CostRecord(
                org_id=org_id,
                import_job_id=job.id,
                team_id=team_id,
                project_id=project_id,
                usage_date=usage_date,
                billing_period_start=usage_date.replace(day=1),
                provider=provider,
                service_name=service_name[:120],
                service_category=_infer_category(service_name, _get(row, "service_category")),
                region=region[:64],
                resource_id=resource_id[:255] if resource_id else None,
                usage_type=usage_type[:160] if usage_type else None,
                charge_category=charge_cat[:24],
                usage_quantity=usage_qty,
                usage_unit=_get(row, "usage_unit")[:32] or None,
                billed_cost=billed_cost,
                effective_cost=effective_cost,
                currency=currency,
                tags_json=tags,
                data_source="csv_import",
                is_demo=False,
                row_hash=row_hash,
            )
            db.add(record)
            seen_in_file.add(row_hash)
            inserted += 1
        except ValueError as exc:
            if len(errors) < MAX_ERROR_SAMPLES:
                errors.append({"row": line_no, "error": str(exc)})

    job.total_rows = total_rows
    job.inserted_rows = inserted
    job.skipped_duplicates = skipped
    job.error_rows = len(errors)
    job.error_summary_json = errors
    job.completed_at = datetime.now(UTC)

    if inserted == 0 and skipped == 0 and errors:
        job.status = "failed"
    elif errors:
        job.status = "partial"
    else:
        job.status = "completed"

    record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=user_id,
        action="import.csv_completed",
        entity_type="billing_import_job",
        entity_id=job.id,
        metadata={
            "file_name": job.file_name,
            "total": total_rows,
            "inserted": inserted,
            "skipped": skipped,
            "errors": len(errors),
        },
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(job)
    return job
