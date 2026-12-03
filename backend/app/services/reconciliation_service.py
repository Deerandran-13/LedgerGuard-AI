from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai.gemini_explainer import generate_risk_explanation
from app.core.exceptions import AppError
from app.db.models import (
    Approval,
    Discrepancy,
    Document,
    GoodsReceipt,
    Invoice,
    PurchaseOrder,
    Reconciliation,
)
from app.engines.matching import evaluate_three_way_match
from app.engines.three_way_matcher import reconcile_three_way
from app.services.audit_service import record_audit_log


def run_reconciliation_batch(db: Session, invoice_id: UUID | None = None) -> list[Reconciliation]:
    """Run Day 1 three-way matching for a specific ORM invoice or all unreconciled invoices."""
    query = select(Invoice)
    if invoice_id is not None:
        query = query.where(Invoice.id == invoice_id)
    else:
        existing_ids = select(Reconciliation.invoice_id).where(Reconciliation.invoice_id.is_not(None))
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
        rec.outcome = "MATCHED" if match.status == "matched" else "MISMATCHED"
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
                    source_references={},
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


def _load_doc_extraction(
    db: Session,
    doc_id: UUID | None,
    label: str,
    organization_id: UUID | None = None,
) -> tuple[Document | None, dict | None]:
    if doc_id is None:
        return None, None
    doc = db.scalar(
        select(Document).options(selectinload(Document.extraction)).where(Document.id == doc_id)
    )
    if doc is None:
        raise AppError(f"{label} document not found.", status_code=404, code="DOCUMENT_NOT_FOUND")
    if organization_id is not None and doc.organization_id != organization_id:
        raise AppError(
            f"Access denied to {label} document in another organization.",
            status_code=403,
            code="FORBIDDEN_CROSS_ORG",
        )
    if doc.extraction is None:
        raise AppError(
            f"{label} document '{doc.original_filename}' has not been processed yet.",
            status_code=400,
            code="DOCUMENT_NOT_PROCESSED",
        )
    return doc, doc.extraction.extracted_data


def run_document_three_way_reconciliation(
    db: Session,
    *,
    po_document_id: UUID | None = None,
    grn_document_id: UUID | None = None,
    invoice_document_id: UUID | None = None,
    organization_id: UUID | None = None,
    actor_id: UUID | None = None,
    actor_name: str = "system",
    use_sie: bool = True,
    price_tolerance_pct: Decimal = Decimal("1.00"),
    qty_tolerance_pct: Decimal = Decimal("0.00"),
) -> Reconciliation:
    """Run Day 3 three-way reconciliation on extracted PO, GRN, and Invoice documents."""
    po_doc, po_data = _load_doc_extraction(db, po_document_id, "Purchase Order", organization_id)
    grn_doc, grn_data = _load_doc_extraction(db, grn_document_id, "Goods Receipt Note", organization_id)
    inv_doc, inv_data = _load_doc_extraction(db, invoice_document_id, "Supplier Invoice", organization_id)

    # Prevent duplicate active reconciliation for exact same invoice document unless new
    if inv_doc is not None:
        existing_same = db.scalar(
            select(Reconciliation).where(
                Reconciliation.invoice_document_id == inv_doc.id,
                Reconciliation.review_decision.in_(["approved", "rejected"]),
            )
        )
        if existing_same is not None:
            raise AppError(
                "This invoice document already has a finalized human review decision.",
                status_code=409,
                code="RECONCILIATION_LOCKED",
            )

    # Check duplicate invoice reference across previously reconciled records
    dup_count = 0
    if inv_data and inv_doc is not None:
        inv_no = ((inv_data.get("invoice") or {}).get("invoice_number") or "").strip()
        if inv_no:
            other_recs = db.scalars(
                select(Reconciliation).where(
                    Reconciliation.invoice_document_id.is_not(None),
                    Reconciliation.invoice_document_id != inv_doc.id,
                )
            ).all()
            for other in other_recs:
                other_doc = db.scalar(
                    select(Document)
                    .options(selectinload(Document.extraction))
                    .where(Document.id == other.invoice_document_id)
                )
                if other_doc and other_doc.extraction:
                    other_no = (
                        (other_doc.extraction.extracted_data.get("invoice") or {}).get(
                            "invoice_number"
                        )
                        or ""
                    ).strip()
                    if other_no and other_no.lower() == inv_no.lower():
                        dup_count += 1

    source_refs = {
        "po_document_id": str(po_doc.id) if po_doc else None,
        "po_filename": po_doc.original_filename if po_doc else None,
        "grn_document_id": str(grn_doc.id) if grn_doc else None,
        "grn_filename": grn_doc.original_filename if grn_doc else None,
        "invoice_document_id": str(inv_doc.id) if inv_doc else None,
        "invoice_filename": inv_doc.original_filename if inv_doc else None,
    }

    result = reconcile_three_way(
        po_data=po_data,
        grn_data=grn_data,
        invoice_data=inv_data,
        source_refs=source_refs,
        duplicate_invoice_count=dup_count,
        use_sie=use_sie,
        price_tolerance_pct=price_tolerance_pct,
        qty_tolerance_pct=qty_tolerance_pct,
    )

    explanation_obj = generate_risk_explanation(
        outcome=result.outcome,
        po_total=str(result.po_total_amount),
        invoice_total=str(result.invoice_total_amount),
        discrepancy_amount=str(result.discrepancy_amount),
        line_item_matches=result.line_item_matches,
        findings=[
            {
                "category": f.category,
                "severity": f.severity,
                "field_name": f.field_name,
                "expected_value": f.expected_value,
                "actual_value": f.actual_value,
                "variance_amount": str(f.variance_amount),
                "explanation": f.explanation,
            }
            for f in result.findings
        ],
    )

    rec = Reconciliation(
        organization_id=organization_id,
        po_document_id=po_doc.id if po_doc else None,
        grn_document_id=grn_doc.id if grn_doc else None,
        invoice_document_id=inv_doc.id if inv_doc else None,
        status=result.status,
        outcome=result.outcome,
        risk_level=result.risk_level,
        risk_score=result.risk_score,
        po_total_amount=result.po_total_amount,
        invoice_total_amount=result.invoice_total_amount,
        discrepancy_amount=result.discrepancy_amount,
        summary=result.summary,
        line_item_matches=result.line_item_matches,
        sie_provider=result.sie_provider,
        sie_embed_model=result.sie_embed_model,
        sie_rerank_model=result.sie_rerank_model,
        processing_duration_ms=result.processing_duration_ms,
        risk_explanation=explanation_obj.model_dump(mode="json"),
    )
    db.add(rec)
    db.flush()

    for finding in result.findings:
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
                source_references=finding.source_references,
            )
        )

    db.add(Approval(reconciliation_id=rec.id, decision="pending"))
    record_audit_log(
        db=db,
        actor_id=actor_id,
        actor_name=actor_name,
        organization_id=organization_id,
        action="THREE_WAY_RECONCILIATION_RUN",
        entity_type="Reconciliation",
        entity_id=str(rec.id),
        details=f"Outcome={result.outcome}, risk={result.risk_level}, findings={len(result.findings)}",
    )
    db.commit()
    db.refresh(rec)
    return rec


def review_reconciliation(
    db: Session,
    reconciliation_id: UUID,
    reviewer_name: str,
    decision: str,
    notes: str | None = None,
    reviewer_id: UUID | None = None,
    organization_id: UUID | None = None,
) -> Reconciliation:
    """Record a human reviewer's decision on a reconciliation (never auto-executes payment)."""
    rec = db.scalar(
        select(Reconciliation)
        .options(selectinload(Reconciliation.discrepancies), selectinload(Reconciliation.approval))
        .where(Reconciliation.id == reconciliation_id)
    )
    if rec is None:
        raise AppError("Reconciliation record not found", status_code=404, code="NOT_FOUND")
    if organization_id is not None and rec.organization_id != organization_id:
        raise AppError(
            "Access denied to reconciliation in another organization.",
            status_code=403,
            code="FORBIDDEN_CROSS_ORG",
        )
    if rec.review_decision in {"approved", "rejected"}:
        raise AppError(
            f"Reconciliation already finalized with decision '{rec.review_decision}'.",
            status_code=409,
            code="REVIEW_ALREADY_FINALIZED",
        )

    rec.reviewed_by = reviewer_name
    rec.review_decision = decision
    rec.review_notes = notes
    rec.reviewed_at = datetime.now(timezone.utc)

    if rec.approval is not None and decision in {"approved", "rejected"}:
        rec.approval.reviewer_id = reviewer_id
        rec.approval.decision = decision
        rec.approval.notes = notes
        rec.approval.decided_at = rec.reviewed_at

    record_audit_log(
        db=db,
        actor_id=reviewer_id,
        actor_name=reviewer_name,
        organization_id=rec.organization_id,
        action=f"RECONCILIATION_REVIEW_{decision.upper()}",
        entity_type="Reconciliation",
        entity_id=str(rec.id),
        details=notes or f"Reviewed by {reviewer_name}: {decision}",
    )
    db.commit()
    db.refresh(rec)
    return rec
