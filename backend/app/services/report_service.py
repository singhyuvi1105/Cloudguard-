from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Anomaly, CostRecord, Recommendation, Report
from app.schemas.governance import ReportCreateRequest


def sanitize_csv_cell(value: object) -> str:
    """Neutralize CSV formula injection (=, +, -, @, tab, CR)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _storage_dir(org_id: UUID) -> Path:
    base = Path(get_settings().LOCAL_STORAGE_PATH) / str(org_id) / "reports"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _build_csv_bytes(
    db: Session, org_id: UUID, is_demo: bool, start_d: date, end_d: date
) -> bytes:
    rows = db.scalars(
        select(CostRecord)
        .where(
            CostRecord.org_id == org_id,
            CostRecord.is_demo.is_(is_demo),
            CostRecord.usage_date >= start_d,
            CostRecord.usage_date <= end_d,
        )
        .order_by(CostRecord.usage_date.desc())
        .limit(10000)
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "usage_date",
            "provider",
            "service_name",
            "service_category",
            "region",
            "resource_id",
            "billed_cost",
            "effective_cost",
            "currency",
            "data_source",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                sanitize_csv_cell(r.usage_date.isoformat()),
                sanitize_csv_cell(r.provider),
                sanitize_csv_cell(r.service_name),
                sanitize_csv_cell(r.service_category),
                sanitize_csv_cell(r.region),
                sanitize_csv_cell(r.resource_id or ""),
                f"{float(r.billed_cost):.4f}",
                f"{float(r.effective_cost):.4f}",
                sanitize_csv_cell(r.currency),
                sanitize_csv_cell(r.data_source),
            ]
        )
    return buf.getvalue().encode("utf-8")


def _build_pdf_bytes(
    db: Session,
    org_id: UUID,
    org_name: str,
    report_type: str,
    dataset_scope: str,
    start_d: date,
    end_d: date,
) -> bytes:
    is_demo = dataset_scope == "demo"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"CLOUDGUARD {report_type}")
    styles = getSampleStyleSheet()
    story: list[object] = []

    story.append(Paragraph("CLOUDGUARD — FinOps Executive Report", styles["Title"]))
    story.append(
        Paragraph(
            f"Organization: {org_name} | Report: {report_type.replace('_', ' ').title()} | "
            f"Scope: {dataset_scope.upper()} | Period: {start_d} to {end_d}",
            styles["Normal"],
        )
    )
    if is_demo:
        story.append(
            Paragraph(
                "NOTE: Generated from clearly labeled SYNTHETIC DEMO DATA (is_demo=true).",
                styles["Italic"],
            )
        )
    story.append(Spacer(1, 14))

    total_spend = float(
        db.scalar(
            select(func.coalesce(func.sum(CostRecord.billed_cost), 0)).where(
                CostRecord.org_id == org_id,
                CostRecord.is_demo.is_(is_demo),
                CostRecord.usage_date >= start_d,
                CostRecord.usage_date <= end_d,
            )
        )
        or 0
    )
    story.append(Paragraph(f"Total Spend in Period: ${total_spend:,.2f} USD", styles["Heading2"]))
    story.append(Spacer(1, 8))

    if report_type == "savings_report":
        recs = db.scalars(
            select(Recommendation)
            .where(Recommendation.org_id == org_id, Recommendation.is_demo.is_(is_demo))
            .order_by(Recommendation.estimated_monthly_savings.desc())
            .limit(20)
        ).all()
        data = [["Title", "Evidence", "Status", "Est. Monthly Savings"]]
        for r in recs:
            data.append(
                [
                    r.title[:52],
                    r.evidence_level,
                    r.status,
                    f"${float(r.estimated_monthly_savings):,.2f}",
                ]
            )
    elif report_type == "anomaly_digest":
        anoms = db.scalars(
            select(Anomaly)
            .where(Anomaly.org_id == org_id, Anomaly.is_demo.is_(is_demo))
            .order_by(Anomaly.detected_date.desc())
            .limit(20)
        ).all()
        data = [["Date", "Service", "Severity", "Actual", "Variance"]]
        for a in anoms:
            data.append(
                [
                    a.detected_date.isoformat(),
                    (a.service_name or "Org Total")[:28],
                    a.severity.upper(),
                    f"${float(a.actual_cost):,.2f}",
                    f"+${float(a.variance_amount):,.2f}",
                ]
            )
    else:
        rows = db.execute(
            select(CostRecord.service_name, CostRecord.provider, func.sum(CostRecord.billed_cost))
            .where(
                CostRecord.org_id == org_id,
                CostRecord.is_demo.is_(is_demo),
                CostRecord.usage_date >= start_d,
                CostRecord.usage_date <= end_d,
            )
            .group_by(CostRecord.service_name, CostRecord.provider)
            .order_by(func.sum(CostRecord.billed_cost).desc())
            .limit(15)
        ).all()
        data = [["Service", "Provider", "Billed Cost (USD)", "Share %"]]
        for svc, prov, cost in rows:
            c = float(cost or 0)
            share = (c / total_spend * 100.0) if total_spend > 0 else 0.0
            data.append([str(svc), str(prov).upper(), f"${c:,.2f}", f"{share:.1f}%"])

    if len(data) == 1:
        data.append(["No records available for selected period", "", "", ""])

    tbl = Table(data, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 16))
    story.append(
        Paragraph(
            "Generated by CLOUDGUARD (Read-Only FinOps Advisor). Pure-Python ReportLab renderer.",
            styles["Normal"],
        )
    )
    doc.build(story)
    return buf.getvalue()


def generate_report(
    db: Session,
    *,
    org_id: UUID,
    org_name: str,
    user_id: UUID,
    payload: ReportCreateRequest,
) -> Report:
    is_demo = payload.dataset_scope == "demo"
    end_d = payload.period_end or (
        db.scalar(
            select(func.max(CostRecord.usage_date)).where(
                CostRecord.org_id == org_id, CostRecord.is_demo.is_(is_demo)
            )
        )
        or date.today()
    )
    start_d = payload.period_start or (end_d - timedelta(days=29))

    fmt = "csv" if payload.report_type == "cost_export_csv" else payload.format
    if fmt == "csv":
        content = _build_csv_bytes(db, org_id, is_demo, start_d, end_d)
        ext = "csv"
    else:
        content = _build_pdf_bytes(
            db, org_id, org_name, payload.report_type, payload.dataset_scope, start_d, end_d
        )
        ext = "pdf"

    rep = Report(
        org_id=org_id,
        created_by=user_id,
        report_type=payload.report_type,
        format=fmt,
        period_start=start_d,
        period_end=end_d,
        dataset_scope=payload.dataset_scope,
        status="processing",
    )
    db.add(rep)
    db.flush()

    target = _storage_dir(org_id) / f"{rep.id}.{ext}"
    target.write_bytes(content)

    rep.storage_key = str(target)
    rep.file_size_bytes = len(content)
    rep.status = "completed"
    rep.completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(rep)
    return rep
