"""Deterministic, explainable review prioritization service.

Computes CRITICAL / HIGH / MEDIUM / LOW priority with human-readable reasons
from verified financial discrepancies, duplicate evidence, missing docs,
uncertain semantic matches, and current review status. Never auto-approves or
uses opaque AI fraud scores.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.intelligence import PriorityItemOut
from app.services.analytics_service import (
    _extract_invoice_meta,
    _load_org_documents_map,
    _load_org_reconciliations,
)

ZERO = Decimal("0.00")


def compute_review_priorities(
    db: Session,
    organization_id: UUID | None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 100,
) -> list[PriorityItemOut]:
    """Rank organization reconciliations by deterministic review priority."""
    recs = _load_org_reconciliations(db, organization_id, start_date, end_date)
    doc_ids = {rec.invoice_document_id for rec in recs if rec.invoice_document_id}
    docs_by_id = _load_org_documents_map(db, doc_ids)

    items: list[PriorityItemOut] = []
    for rec in recs:
        inv_doc = docs_by_id.get(rec.invoice_document_id) if rec.invoice_document_id else None
        sup_name, _, inv_num = _extract_invoice_meta(inv_doc)
        disc_amt = Decimal(rec.discrepancy_amount or ZERO).quantize(Decimal("0.01"))
        inv_amt = Decimal(rec.invoice_total_amount or ZERO).quantize(Decimal("0.01"))
        review_status = rec.approval.decision if rec.approval else (rec.review_decision or "pending")

        score = 0
        reasons: list[str] = []
        cats = {d.category for d in rec.discrepancies}

        if "duplicate_invoice" in cats:
            score += 45
            reasons.append("Potential duplicate invoice evidence detected.")
        if "gstin_mismatch" in cats:
            score += 35
            reasons.append("Supplier GSTIN differs between PO and Supplier Invoice.")
        if "quantity_exceeds_grn" in cats:
            score += 30
            reasons.append("Invoiced quantity exceeds GRN accepted quantity.")
        if "price_mismatch" in cats:
            score += 25
            reasons.append("Invoice unit price exceeds Purchase Order price.")
        if "missing_po" in cats or "missing_grn" in cats or rec.outcome == "INSUFFICIENT_DOCUMENTS":
            score += 25
            reasons.append("Missing supporting PO or GRN document.")
        if "gst_rate_mismatch" in cats or "invoice_total_inconsistency" in cats:
            score += 20
            reasons.append("GST rate or invoice math inconsistency detected.")
        if "uncertain_semantic_match" in cats or rec.outcome == "NEEDS_REVIEW":
            score += 15
            reasons.append("Uncertain semantic line-item match requires human confirmation.")

        if disc_amt >= Decimal("25000.00"):
            score += 25
            reasons.append(f"High financial discrepancy exposure (INR {disc_amt}).")
        elif disc_amt >= Decimal("5000.00"):
            score += 15
            reasons.append(f"Moderate financial discrepancy exposure (INR {disc_amt}).")
        elif disc_amt > ZERO:
            score += 5
            reasons.append(f"Minor variance detected (INR {disc_amt}).")

        if review_status == "pending" and score > 0:
            score += 10
            reasons.append("Pending human approval decision.")
        elif review_status in {"approved", "rejected"}:
            score = max(0, score - 20)
            reasons.append(f"Already reviewed ({review_status}).")

        if not reasons:
            reasons.append("All three-way checks matched within deterministic policy.")

        if score >= 65:
            level = "CRITICAL"
        elif score >= 40:
            level = "HIGH"
        elif score >= 15:
            level = "MEDIUM"
        else:
            level = "LOW"

        items.append(
            PriorityItemOut(
                reconciliation_id=rec.id,
                invoice_number=inv_num,
                supplier_name=sup_name,
                priority_level=level,
                priority_score=min(score, 100),
                discrepancy_amount=disc_amt,
                invoice_total_amount=inv_amt,
                outcome=rec.outcome,
                review_status=review_status,
                reasons=reasons,
                created_at=rec.created_at,
            )
        )

    items.sort(key=lambda x: (x.priority_score, x.discrepancy_amount), reverse=True)
    return items[:limit]
