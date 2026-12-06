"""Financial leakage / exposure analysis service.

Aggregates verified deterministic discrepancy exposure using Python Decimal
without double-counting overlapping findings on the same reconciliation.
Distinguishes potential exposure from human-confirmed, approved, and rejected
findings, and never reports potential exposure as 'money saved' or 'recovered'.
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.intelligence import (
    ExposureCategorySummary,
    ExposureItemOut,
    FinancialExposureOut,
)
from app.services.analytics_service import (
    _extract_invoice_meta,
    _load_org_documents_map,
    _load_org_reconciliations,
)

ZERO = Decimal("0.00")

CATEGORY_LABELS = {
    "price_mismatch": "Invoice Price > PO Price",
    "quantity_exceeds_grn": "Invoice Quantity > Received Quantity",
    "gst_rate_mismatch": "GST Rate Mismatch",
    "gstin_mismatch": "Supplier GSTIN Mismatch",
    "duplicate_invoice": "Duplicate Invoice Exposure",
    "invoice_total_inconsistency": "Invoice Math / Taxable Value Mismatch",
    "total_amount_mismatch": "Invoice Total Mismatch",
}


def compute_financial_exposure(
    db: Session,
    organization_id: UUID | None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> FinancialExposureOut:
    """Compute non-double-counted financial exposure across org reconciliations."""
    recs = _load_org_reconciliations(db, organization_id, start_date, end_date)
    doc_ids = {rec.invoice_document_id for rec in recs if rec.invoice_document_id}
    docs_by_id = _load_org_documents_map(db, doc_ids)

    potential_exposure = ZERO
    human_confirmed = ZERO
    approved_correction = ZERO
    rejected_finding = ZERO

    cat_totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cat_counts: dict[str, int] = defaultdict(int)
    items: list[ExposureItemOut] = []

    for rec in recs:
        inv_doc = docs_by_id.get(rec.invoice_document_id) if rec.invoice_document_id else None
        sup_name, _, inv_num = _extract_invoice_meta(inv_doc)

        app_decision = rec.approval.decision if rec.approval else (rec.review_decision or "pending")
        if app_decision == "approved":
            bucket = "approved_correction"
            review_status = "approved"
        elif app_decision == "rejected" or rec.review_decision == "rejected":
            bucket = "rejected_finding"
            review_status = "rejected"
        elif rec.review_decision == "approved":
            bucket = "human_confirmed"
            review_status = "confirmed"
        else:
            bucket = "potential_exposure"
            review_status = "pending"

        # Deduplicate exposure per reconciliation:
        # Take the primary quantified discrepancy category (or cap sum of line-level
        # discrepancies at reconciliation.discrepancy_amount when > 0, never double-counting
        # both line-item variance and total_amount_mismatch for the same variance).
        quantified = [
            d for d in rec.discrepancies
            if Decimal(d.variance_amount or ZERO) > ZERO
        ]
        if not quantified:
            continue

        # Exclude redundant total_amount_mismatch if specific line/duplicate/math findings already quantify it
        non_total = [d for d in quantified if d.category != "total_amount_mismatch"]
        selected_discrepancies = non_total if non_total else quantified

        # Cap per-reconciliation exposure at the authoritative discrepancy_amount when present
        # unless duplicate_invoice (where entire invoice value is exposed).
        has_dup = any(d.category == "duplicate_invoice" for d in selected_discrepancies)
        raw_sum = sum((Decimal(d.variance_amount) for d in selected_discrepancies), ZERO)
        rec_cap = Decimal(rec.discrepancy_amount or ZERO)
        effective_total = raw_sum if (has_dup or rec_cap == ZERO) else min(raw_sum, rec_cap)
        if effective_total <= ZERO:
            effective_total = raw_sum

        if bucket == "potential_exposure":
            potential_exposure += effective_total
        elif bucket == "human_confirmed":
            human_confirmed += effective_total
        elif bucket == "approved_correction":
            approved_correction += effective_total
        else:
            rejected_finding += effective_total

        # Attribute proportionally/uniquely to categories without exceeding effective_total
        remaining = effective_total
        for d in selected_discrepancies:
            if remaining <= ZERO:
                break
            d_var = min(Decimal(d.variance_amount), remaining).quantize(Decimal("0.01"))
            remaining -= d_var
            cat_totals[d.category] += d_var
            cat_counts[d.category] += 1

            expected_amt = ZERO
            actual_amt = d_var
            try:
                if d.expected_value is not None:
                    expected_amt = Decimal(str(d.expected_value).replace(",", "").strip())
            except Exception:
                expected_amt = ZERO
            try:
                if d.actual_value is not None:
                    actual_amt = Decimal(str(d.actual_value).replace(",", "").strip())
            except Exception:
                actual_amt = d_var

            items.append(
                ExposureItemOut(
                    reconciliation_id=rec.id,
                    supplier_name=sup_name,
                    invoice_number=inv_num,
                    category=d.category,
                    expected_amount=expected_amt.quantize(Decimal("0.01")),
                    actual_amount=actual_amt.quantize(Decimal("0.01")),
                    difference_amount=d_var,
                    currency="INR",
                    exposure_bucket=bucket,
                    review_status=review_status,
                    source_references=dict(d.source_references or {}),
                    explanation=d.explanation,
                )
            )

    by_category = [
        ExposureCategorySummary(
            category=cat,
            label=CATEGORY_LABELS.get(cat, cat.replace("_", " ").title()),
            finding_count=cat_counts[cat],
            total_exposure=total.quantize(Decimal("0.01")),
        )
        for cat, total in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    total_supported = (
        potential_exposure + human_confirmed + approved_correction + rejected_finding
    ).quantize(Decimal("0.01"))

    return FinancialExposureOut(
        currency="INR",
        potential_exposure=potential_exposure.quantize(Decimal("0.01")),
        human_confirmed_discrepancy=human_confirmed.quantize(Decimal("0.01")),
        approved_correction_amount=approved_correction.quantize(Decimal("0.01")),
        rejected_finding_amount=rejected_finding.quantize(Decimal("0.01")),
        total_supported_exposure=total_supported,
        methodology_note=(
            "Exposure is computed from deterministic Decimal discrepancies, deduplicated per "
            "reconciliation so line-item and grand-total variances are never counted twice. "
            "Potential exposure represents unreviewed risk, not money saved."
        ),
        by_category=by_category,
        items=items,
    )
