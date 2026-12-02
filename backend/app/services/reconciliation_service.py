from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Approval, Discrepancy, GoodsReceipt, Invoice, PurchaseOrder, Reconciliation
from app.engines.matching import evaluate_three_way_match
from app.services.audit_service import record_audit_log


def run_reconciliation_batch(db: Session, invoice_id: UUID | None = None) -> list[Reconciliation]:
    """Run three-way matching for a specific invoice or all unreconciled invoices."""
    query = select(Invoice)
    if invoice_id is not None:
        query = query.where(Invoice.id == invoice_id)
    else:
        existing_ids = select(Reconciliation.invoice_id)
        query = query.where(Invoice.id.not_in(existing_ids))

    invoices = list(db.scalars(query).all())
    created_or_updated: list[Reconciliation] = []

    for invoice in invoices:
        po = (
            db.get(PurchaseOrder, invoice.purchase_order_id)
            if invoice.purchase_order_id is not None
            else None
        )
        grn = None
        if po is not None:
            grn = db.scalar(
                select(GoodsReceipt).where(GoodsReceipt.purchase_order_id == po.id).limit(1)
            )

        dup_count = db.scalar(
            select(func.count(Invoice.id)).where(
                Invoice.id != invoice.id,
                Invoice.invoice_number == invoice.invoice_number,
                Invoice.supplier_id == invoice.supplier_id,
            )
        ) or 0

        match = evaluate_three_way_match(
            invoice=invoice,
            purchase_order=po,
            goods_receipt=grn,
            duplicate_count=int(dup_count),
        )

        rec = db.scalar(select(Reconciliation).where(Reconciliation.invoice_id == invoice.id))
        if rec is None:
            rec = Reconciliation(invoice_id=invoice.id)
            db.add(rec)
            db.flush()
        else:
            for old_disc in list(rec.discrepancies):
                db.delete(old_disc)

        rec.purchase_order_id = po.id if po else None
        rec.goods_receipt_id = grn.id if grn else None
        rec.status = match.status
        rec.risk_level = match.risk_level
        rec.risk_score = match.risk_score
        rec.po_total_amount = match.po_total_amount
        rec.invoice_total_amount = match.invoice_total_amount
        rec.discrepancy_amount = match.discrepancy_amount
        rec.summary = match.summary

        for finding in match.findings:
            db.add(
                Discrepancy(
                    reconciliation_id=rec.id,
                    category=finding.category,
                    severity=finding.severity,
                    field_name=finding.field_name,
                    expected_value=finding.expected_value,
                    actual_value=finding.actual_value,
                    variance_amount=finding.variance_amount,
                    explanation=finding.explanation,
                )
            )

        if rec.approval is None:
            db.add(Approval(reconciliation_id=rec.id, decision="pending"))

        invoice.status = "verified" if match.status == "matched" else "flagged"

        record_audit_log(
            db=db,
            action="RECONCILIATION_RUN",
            entity_type="Reconciliation",
            entity_id=str(rec.id),
            details=f"Invoice {invoice.invoice_number}: status={match.status}, risk={match.risk_level}",
        )
        created_or_updated.append(rec)

    db.commit()
    for rec in created_or_updated:
        db.refresh(rec)
    return created_or_updated
