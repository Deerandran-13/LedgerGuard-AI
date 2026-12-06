"""Downloadable CSV financial intelligence report generator.

Strictly scoped to the authenticated user's organization, with explicit UTC
generation timestamp, INR formatting, source reconciliation IDs, and clear
distinction between potential exposure and human-confirmed amounts.
"""

import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import io
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Approval, Reconciliation
from app.services.analytics_service import (
    _extract_invoice_meta,
    _load_org_documents_map,
    _load_org_reconciliations,
    list_supplier_intelligence,
)
from app.services.duplicate_detector import detect_duplicate_invoices
from app.services.exposure_service import compute_financial_exposure

ZERO = Decimal("0.00")


def _inr(val: Decimal | str | None) -> str:
    d = Decimal(val or ZERO).quantize(Decimal("0.01"))
    return f"INR {d:,.2f}"


class _SafeCSVWriter:
    """Wrap csv.writer to neutralize spreadsheet formula injection."""

    _FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

    def __init__(self, buf: io.StringIO) -> None:
        self._writer = csv.writer(buf)

    def writerow(self, row: list[object]) -> None:
        safe_row: list[object] = []
        for cell in row:
            if isinstance(cell, str) and cell and cell[0] in self._FORMULA_PREFIXES:
                safe_row.append(f"'{cell}")
            else:
                safe_row.append(cell)
        self._writer.writerow(safe_row)


def generate_financial_report_csv(
    db: Session,
    organization_id: UUID | None,
    report_type: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[str, str]:
    """Generate RFC-4180 CSV content and filename for the requested report_type."""
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    buf = io.StringIO()
    writer = _SafeCSVWriter(buf)
    writer.writerow(["Report Type", report_type, "Generated At", generated_at])
    writer.writerow([
        "Date Filter",
        f"{start_date.isoformat() if start_date else 'ALL'} to {end_date.isoformat() if end_date else 'ALL'}",
        "Note",
        "Potential exposure represents unreviewed risk, not confirmed savings.",
    ])
    writer.writerow([])

    if report_type == "reconciliation_summary":
        recs = _load_org_reconciliations(db, organization_id, start_date, end_date)
        docs = _load_org_documents_map(db, {r.invoice_document_id for r in recs if r.invoice_document_id})
        writer.writerow([
            "Reconciliation ID", "Invoice Number", "Supplier", "Outcome",
            "Risk Level", "PO Total (INR)", "Invoice Total (INR)",
            "Discrepancy (INR)", "Review Status", "Created At",
        ])
        for r in recs:
            sup_name, _, inv_num = _extract_invoice_meta(docs.get(r.invoice_document_id))
            rev = r.approval.decision if r.approval else (r.review_decision or "pending")
            writer.writerow([
                str(r.id), inv_num or "", sup_name or "", r.outcome, r.risk_level,
                _inr(r.po_total_amount), _inr(r.invoice_total_amount),
                _inr(r.discrepancy_amount), rev, r.created_at.isoformat(),
            ])

    elif report_type == "discrepancy_report":
        recs = _load_org_reconciliations(db, organization_id, start_date, end_date)
        docs = _load_org_documents_map(db, {r.invoice_document_id for r in recs if r.invoice_document_id})
        writer.writerow([
            "Reconciliation ID", "Invoice Number", "Supplier", "Category",
            "Severity", "Expected", "Actual", "Variance (INR)", "Review Status", "Explanation",
        ])
        for r in recs:
            sup_name, _, inv_num = _extract_invoice_meta(docs.get(r.invoice_document_id))
            rev = r.approval.decision if r.approval else (r.review_decision or "pending")
            for d in r.discrepancies:
                writer.writerow([
                    str(r.id), inv_num or "", sup_name or "", d.category, d.severity,
                    d.expected_value or "", d.actual_value or "", _inr(d.variance_amount),
                    rev, d.explanation,
                ])

    elif report_type == "supplier_analysis":
        suppliers = list_supplier_intelligence(db, organization_id, limit=200)
        writer.writerow([
            "Supplier Key", "Supplier Name", "GSTIN", "Invoices Processed",
            "Total Value (INR)", "Discrepancies", "Repeated Categories",
            "Historical Discrepancy (INR)", "Indicator", "Observed Rate",
        ])
        for s in suppliers:
            writer.writerow([
                s.supplier_key, s.supplier_name, s.gstin or "", s.invoices_processed,
                _inr(s.total_invoice_value), s.discrepancy_count,
                "; ".join(s.repeated_discrepancy_categories),
                _inr(s.historical_discrepancy_amount),
                s.risk_indicator.indicator_label,
                str(s.risk_indicator.observed_discrepancy_rate or "N/A"),
            ])

    elif report_type == "financial_exposure":
        exp = compute_financial_exposure(db, organization_id, start_date, end_date)
        writer.writerow(["Potential Exposure (Unreviewed)", _inr(exp.potential_exposure)])
        writer.writerow(["Human-Confirmed Discrepancy", _inr(exp.human_confirmed_discrepancy)])
        writer.writerow(["Approved Correction Amount", _inr(exp.approved_correction_amount)])
        writer.writerow(["Rejected Finding Amount", _inr(exp.rejected_finding_amount)])
        writer.writerow([])
        writer.writerow([
            "Reconciliation ID", "Invoice Number", "Supplier", "Category",
            "Exposure Bucket", "Difference (INR)", "Review Status", "Explanation",
        ])
        for item in exp.items:
            writer.writerow([
                str(item.reconciliation_id), item.invoice_number or "", item.supplier_name or "",
                item.category, item.exposure_bucket, _inr(item.difference_amount),
                item.review_status, item.explanation,
            ])

    elif report_type == "duplicate_invoices":
        dups = detect_duplicate_invoices(db, organization_id)
        writer.writerow([
            "Primary Doc ID", "Duplicate Doc ID", "Supplier", "Primary Invoice",
            "Duplicate Invoice", "Primary Total (INR)", "Duplicate Total (INR)",
            "Confidence", "Signal Score", "Reasons",
        ])
        for d in dups:
            writer.writerow([
                str(d.primary_document_id), str(d.duplicate_document_id), d.supplier_name or "",
                d.primary_invoice_number or "", d.duplicate_invoice_number or "",
                _inr(d.primary_total), _inr(d.duplicate_total),
                d.confidence_category, d.signal_score, " | ".join(d.reasons),
            ])

    elif report_type == "approval_history":
        query = (
            select(Approval, Reconciliation)
            .join(Reconciliation, Approval.reconciliation_id == Reconciliation.id)
            .order_by(Approval.created_at.desc())
        )
        if organization_id is not None:
            query = query.where(Reconciliation.organization_id == organization_id)
        rows = db.execute(query).all()
        writer.writerow([
            "Approval ID", "Reconciliation ID", "Decision", "Outcome",
            "Invoice Total (INR)", "Discrepancy (INR)", "Reviewed By", "Decided At", "Notes",
        ])
        for app, rec in rows:
            writer.writerow([
                str(app.id), str(rec.id), app.decision, rec.outcome,
                _inr(rec.invoice_total_amount), _inr(rec.discrepancy_amount),
                rec.reviewed_by or "", app.decided_at.isoformat() if app.decided_at else "",
                app.notes or "",
            ])
    else:
        raise ValueError(f"Unsupported report_type: {report_type}")

    filename = f"ledgerguard_{report_type}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
    return buf.getvalue(), filename
