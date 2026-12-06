from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Approval, AuditLog, Document, Reconciliation
from app.schemas.analytics import (
    AnalyticsOverviewOut,
    ApprovalQueueItemOut,
    ApprovalWorkflowCounts,
    DiscrepancyBucket,
    MonthlyMetric,
    OutcomeBucket,
    SupplierDetailOut,
    SupplierIntelligenceOut,
    SupplierMonthlyTrend,
    SupplierRiskIndicator,
    SupplierTransactionItem,
)

ZERO = Decimal("0.00")

OUTCOME_ORDER = [
    "MATCHED",
    "MATCHED_WITH_TOLERANCE",
    "PARTIALLY_MATCHED",
    "NEEDS_REVIEW",
    "MISMATCHED",
    "INSUFFICIENT_DOCUMENTS",
]

DISCREPANCY_CATEGORIES = [
    ("quantity", "Quantity Mismatch", {"quantity_exceeds_grn", "partial_delivery", "partial_invoicing"}),
    ("price", "Price Mismatch", {"price_mismatch"}),
    ("gst", "GST Mismatch", {"gst_rate_mismatch", "gstin_mismatch"}),
    ("duplicate", "Duplicate Invoice", {"duplicate_invoice", "duplicate_line_item"}),
    ("missing_goods", "Missing Goods / PO", {"missing_in_grn", "missing_po", "missing_grn", "missing_invoice_item", "unmatched_invoice_item"}),
    ("total", "Total Amount Mismatch", {"total_amount_mismatch", "invoice_total_inconsistency"}),
]


def _date_bounds(
    start_date: date | None, end_date: date | None
) -> tuple[datetime | None, datetime | None]:
    start_dt = (
        datetime.combine(start_date, time.min, tzinfo=timezone.utc) if start_date else None
    )
    end_dt = datetime.combine(end_date, time.max, tzinfo=timezone.utc) if end_date else None
    return start_dt, end_dt


def _load_org_reconciliations(
    db: Session,
    organization_id: UUID | None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[Reconciliation]:
    start_dt, end_dt = _date_bounds(start_date, end_date)
    query = (
        select(Reconciliation)
        .options(selectinload(Reconciliation.discrepancies), selectinload(Reconciliation.approval))
        .order_by(Reconciliation.created_at.desc())
    )
    if organization_id is not None:
        query = query.where(Reconciliation.organization_id == organization_id)
    if start_dt is not None:
        query = query.where(Reconciliation.created_at >= start_dt)
    if end_dt is not None:
        query = query.where(Reconciliation.created_at <= end_dt)
    return list(db.scalars(query).all())


def _load_org_documents_map(db: Session, doc_ids: set[UUID]) -> dict[UUID, Document]:
    if not doc_ids:
        return {}
    docs = db.scalars(
        select(Document)
        .options(selectinload(Document.extraction))
        .where(Document.id.in_(doc_ids))
    ).all()
    return {d.id: d for d in docs}


def _extract_invoice_meta(doc: Document | None) -> tuple[str | None, str | None, str | None]:
    if doc is None or doc.extraction is None or not doc.extraction.extracted_data:
        return None, None, None
    data = doc.extraction.extracted_data
    sup = data.get("supplier") or {}
    inv = data.get("invoice") or {}
    return sup.get("name"), sup.get("gstin"), inv.get("invoice_number")


def get_analytics_overview(
    db: Session,
    organization_id: UUID | None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AnalyticsOverviewOut:
    """Compute organization-scoped KPIs and chart series from persisted records."""
    start_dt, end_dt = _date_bounds(start_date, end_date)
    doc_query = select(func.count(Document.id)).where(
        Document.extraction_status.in_(["completed", "needs_review", "corrected"])
    )
    if organization_id is not None:
        doc_query = doc_query.where(Document.organization_id == organization_id)
    if start_dt is not None:
        doc_query = doc_query.where(Document.created_at >= start_dt)
    if end_dt is not None:
        doc_query = doc_query.where(Document.created_at <= end_dt)
    total_docs_processed = int(db.scalar(doc_query) or 0)

    recs = _load_org_reconciliations(db, organization_id, start_date, end_date)

    total_inv_value = ZERO
    total_disc_value = ZERO
    matched_count = 0
    review_count = 0
    pending_app = 0
    approved_app = 0
    rejected_app = 0

    outcome_counts: dict[str, int] = {k: 0 for k in OUTCOME_ORDER}
    monthly_map: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"invoice": ZERO, "review": ZERO, "discrepancy": ZERO}
    )
    disc_counts: dict[str, int] = {cat_key: 0 for cat_key, _, _ in DISCREPANCY_CATEGORIES}

    for rec in recs:
        inv_amt = Decimal(rec.invoice_total_amount or ZERO).quantize(Decimal("0.01"))
        disc_amt = Decimal(rec.discrepancy_amount or ZERO).quantize(Decimal("0.01"))
        total_inv_value += inv_amt
        total_disc_value += disc_amt

        outcome = (rec.outcome or "NEEDS_REVIEW").upper()
        outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1

        is_matched = outcome in {"MATCHED", "MATCHED_WITH_TOLERANCE"}
        if is_matched:
            matched_count += 1
        else:
            review_count += 1

        month_key = rec.created_at.strftime("%Y-%m") if rec.created_at else "unknown"
        monthly_map[month_key]["invoice"] += inv_amt
        if not is_matched:
            monthly_map[month_key]["review"] += inv_amt
        monthly_map[month_key]["discrepancy"] += disc_amt

        for d in rec.discrepancies:
            for cat_key, _, raw_cats in DISCREPANCY_CATEGORIES:
                if d.category in raw_cats:
                    disc_counts[cat_key] += 1
                    break

        decision = rec.approval.decision if rec.approval else "pending"
        if decision == "approved":
            approved_app += 1
        elif decision == "rejected":
            rejected_app += 1
        else:
            pending_app += 1

    monthly_series = [
        MonthlyMetric(
            month=m,
            invoice_value=vals["invoice"].quantize(Decimal("0.01")),
            review_value=vals["review"].quantize(Decimal("0.01")),
            discrepancy_value=vals["discrepancy"].quantize(Decimal("0.01")),
        )
        for m, vals in sorted(monthly_map.items())
    ]

    return AnalyticsOverviewOut(
        total_invoice_value_processed=total_inv_value.quantize(Decimal("0.01")),
        total_documents_processed=total_docs_processed,
        total_reconciliations=len(recs),
        matched_transactions=matched_count,
        review_required_transactions=review_count,
        potential_discrepancy_value=total_disc_value.quantize(Decimal("0.01")),
        pending_approvals=pending_app,
        completed_approvals=approved_app + rejected_app,
        outcome_distribution=[
            OutcomeBucket(outcome=k, count=outcome_counts.get(k, 0)) for k in OUTCOME_ORDER
        ],
        monthly_processing=monthly_series,
        discrepancy_distribution=[
            DiscrepancyBucket(category=k, label=lbl, count=disc_counts[k])
            for k, lbl, _ in DISCREPANCY_CATEGORIES
        ],
        approval_workflow=ApprovalWorkflowCounts(
            pending=pending_app, approved=approved_app, rejected=rejected_app
        ),
    )


def _extract_supplier_identity(
    db: Session, rec: Reconciliation, doc_cache: dict[str, Document | None]
) -> tuple[str, str, str | None, str | None]:
    """Return (supplier_key, supplier_name, gstin, invoice_number) from linked extracted docs."""
    for doc_id in (rec.invoice_document_id, rec.po_document_id, rec.grn_document_id):
        if not doc_id:
            continue
        key = str(doc_id)
        if key not in doc_cache:
            doc_cache[key] = db.scalar(
                select(Document).options(selectinload(Document.extraction)).where(Document.id == doc_id)
            )
        doc = doc_cache[key]
        if doc and doc.extraction and doc.extraction.extracted_data:
            data = doc.extraction.extracted_data
            sup = data.get("supplier") or {}
            name = sup.get("name")
            gstin = sup.get("gstin")
            inv_no = (data.get("invoice") or {}).get("invoice_number")
            if gstin or name:
                s_key = (gstin or name).strip().upper()
                return s_key, (name or gstin or "Unknown Supplier"), gstin, inv_no
    return "UNASSIGNED", "Unassigned Supplier", None, None


def _compute_supplier_indicator(
    total: int, flagged: int, total_disc_amt: Decimal
) -> SupplierRiskIndicator:
    formula = "observed_discrepancy_rate = flagged_reconciliations / total_reconciliations"
    min_note = "Minimum 2 reconciliations required before calculating an observed discrepancy rate."
    if total < 2:
        return SupplierRiskIndicator(
            level="INSUFFICIENT_DATA",
            indicator_label="INSUFFICIENT_DATA",
            minimum_evidence_note=min_note,
            observed_discrepancy_rate=None,
            formula=formula,
            factors=[f"Only {total} reconciliation(s) recorded; minimum 2 required for rate."],
        )
    rate = (Decimal(flagged) / Decimal(total)).quantize(Decimal("0.0001"))
    if rate >= Decimal("0.50"):
        level = "HIGH"
        label = "HIGH_OBSERVED_DISCREPANCY_RATE"
    elif rate >= Decimal("0.20"):
        level = "ELEVATED"
        label = "ELEVATED_OBSERVED_DISCREPANCY_RATE"
    else:
        level = "LOW"
        label = "LOW_OBSERVED_DISCREPANCY_RATE"
    return SupplierRiskIndicator(
        level=level,
        indicator_label=label,
        minimum_evidence_note=min_note,
        observed_discrepancy_rate=rate,
        formula=formula,
        factors=[
            f"{flagged} of {total} reconciliation(s) had discrepancies or required review.",
            f"Cumulative historical discrepancy value: INR {total_disc_amt.quantize(Decimal('0.01'))}.",
        ],
    )


def list_supplier_intelligence(
    db: Session,
    organization_id: UUID | None,
    sort_by: str = "value",
    limit: int = 50,
    offset: int = 0,
) -> list[SupplierIntelligenceOut]:
    """Aggregate persisted supplier metrics scoped to the organization."""
    recs = _load_org_reconciliations(db, organization_id)
    doc_cache: dict[str, Document | None] = {}
    grouped: dict[str, dict] = {}

    for rec in recs:
        s_key, s_name, gstin, _ = _extract_supplier_identity(db, rec, doc_cache)
        entry = grouped.setdefault(
            s_key,
            {
                "supplier_key": s_key,
                "supplier_name": s_name,
                "gstin": gstin,
                "invoices_processed": 0,
                "total_invoice_value": ZERO,
                "successful_reconciliations": 0,
                "discrepancy_count": 0,
                "pending_review_count": 0,
                "historical_discrepancy_amount": ZERO,
                "flagged_recs": 0,
                "category_counts": defaultdict(int),
                "last_activity_at": None,
            },
        )
        entry["invoices_processed"] += 1
        entry["total_invoice_value"] += Decimal(rec.invoice_total_amount or ZERO)
        entry["historical_discrepancy_amount"] += Decimal(rec.discrepancy_amount or ZERO)
        entry["discrepancy_count"] += len(rec.discrepancies)
        for d in rec.discrepancies:
            entry["category_counts"][d.category] += 1
        if rec.outcome in {"MATCHED", "MATCHED_WITH_TOLERANCE"}:
            entry["successful_reconciliations"] += 1
        else:
            entry["flagged_recs"] += 1
        if (rec.approval and rec.approval.decision == "pending") or rec.review_decision is None:
            entry["pending_review_count"] += 1
        if entry["last_activity_at"] is None or (
            rec.created_at and rec.created_at > entry["last_activity_at"]
        ):
            entry["last_activity_at"] = rec.created_at

    items = [
        SupplierIntelligenceOut(
            supplier_key=v["supplier_key"],
            supplier_name=v["supplier_name"],
            gstin=v["gstin"],
            invoices_processed=v["invoices_processed"],
            total_invoice_value=v["total_invoice_value"].quantize(Decimal("0.01")),
            successful_reconciliations=v["successful_reconciliations"],
            discrepancy_count=v["discrepancy_count"],
            repeated_discrepancy_categories=sorted(
                [cat for cat, cnt in v["category_counts"].items() if cnt >= 2]
            ),
            pending_review_count=v["pending_review_count"],
            historical_discrepancy_amount=v["historical_discrepancy_amount"].quantize(Decimal("0.01")),
            last_activity_at=v["last_activity_at"],
            risk_indicator=_compute_supplier_indicator(
                v["invoices_processed"], v["flagged_recs"], v["historical_discrepancy_amount"]
            ),
        )
        for v in grouped.values()
    ]

    if sort_by == "discrepancies":
        items.sort(key=lambda x: x.discrepancy_count, reverse=True)
    elif sort_by == "pending":
        items.sort(key=lambda x: x.pending_review_count, reverse=True)
    elif sort_by == "recent":
        items.sort(
            key=lambda x: x.last_activity_at or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
    else:
        items.sort(key=lambda x: x.total_invoice_value, reverse=True)

    return items[offset : offset + limit]


def get_supplier_detail(
    db: Session, organization_id: UUID | None, supplier_key: str
) -> SupplierDetailOut | None:
    """Retrieve detailed transaction history and mismatch trends for a single supplier."""
    target_key = supplier_key.strip().upper()
    recs = _load_org_reconciliations(db, organization_id)
    doc_cache: dict[str, Document | None] = {}

    matching_recs: list[tuple[Reconciliation, str | None]] = []
    summary_name = target_key
    summary_gstin: str | None = None

    for rec in recs:
        s_key, s_name, gstin, inv_no = _extract_supplier_identity(db, rec, doc_cache)
        if s_key == target_key:
            matching_recs.append((rec, inv_no))
            summary_name = s_name
            summary_gstin = gstin

    if not matching_recs:
        return None

    outcome_counts: dict[str, int] = {k: 0 for k in OUTCOME_ORDER}
    breakdown = {"quantity": 0, "price": 0, "gst": 0, "duplicate": 0, "other": 0}
    total_val = ZERO
    total_disc = ZERO
    matched = 0
    flagged = 0
    pending = 0
    disc_total_count = 0
    cat_counts: dict[str, int] = defaultdict(int)
    monthly_map: dict[str, dict] = {}
    txs: list[SupplierTransactionItem] = []

    for rec, inv_no in matching_recs:
        inv_amt = Decimal(rec.invoice_total_amount or ZERO).quantize(Decimal("0.01"))
        disc_amt = Decimal(rec.discrepancy_amount or ZERO).quantize(Decimal("0.01"))
        total_val += inv_amt
        total_disc += disc_amt
        outcome_counts[rec.outcome] = outcome_counts.get(rec.outcome, 0) + 1
        disc_total_count += len(rec.discrepancies)
        month_key = rec.created_at.strftime("%Y-%m") if rec.created_at else "unknown"
        m_bucket = monthly_map.setdefault(
            month_key,
            {"reconciliations": 0, "invoice_value": ZERO, "discrepancy_value": ZERO},
        )
        m_bucket["reconciliations"] += 1
        m_bucket["invoice_value"] += inv_amt
        m_bucket["discrepancy_value"] += disc_amt
        for d in rec.discrepancies:
            cat_counts[d.category] += 1
        if rec.outcome in {"MATCHED", "MATCHED_WITH_TOLERANCE"}:
            matched += 1
        else:
            flagged += 1
        if rec.approval and rec.approval.decision == "pending":
            pending += 1

        for d in rec.discrepancies:
            if d.category in {"quantity_exceeds_grn", "partial_delivery", "partial_invoicing"}:
                breakdown["quantity"] += 1
            elif d.category == "price_mismatch":
                breakdown["price"] += 1
            elif d.category in {"gst_rate_mismatch", "gstin_mismatch"}:
                breakdown["gst"] += 1
            elif d.category in {"duplicate_invoice", "duplicate_line_item"}:
                breakdown["duplicate"] += 1
            else:
                breakdown["other"] += 1

        txs.append(
            SupplierTransactionItem(
                reconciliation_id=rec.id,
                invoice_number=inv_no,
                outcome=rec.outcome,
                risk_level=rec.risk_level,
                invoice_total_amount=inv_amt,
                discrepancy_amount=disc_amt,
                review_decision=rec.review_decision,
                created_at=rec.created_at,
            )
        )

    rec_ids = [str(r.id) for r, _ in matching_recs]
    audit_query = (
        select(AuditLog)
        .where(AuditLog.entity_id.in_(rec_ids))
        .order_by(AuditLog.created_at.desc())
        .limit(20)
    )
    if organization_id is not None:
        audit_query = audit_query.where(AuditLog.organization_id == organization_id)
    audits = [
        {
            "id": str(a.id),
            "action": a.action,
            "actor_name": a.actor_name,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in db.scalars(audit_query).all()
    ]

    summary = SupplierIntelligenceOut(
        supplier_key=target_key,
        supplier_name=summary_name,
        gstin=summary_gstin,
        invoices_processed=len(matching_recs),
        total_invoice_value=total_val.quantize(Decimal("0.01")),
        successful_reconciliations=matched,
        discrepancy_count=disc_total_count,
        repeated_discrepancy_categories=sorted([c for c, cnt in cat_counts.items() if cnt >= 2]),
        pending_review_count=pending,
        historical_discrepancy_amount=total_disc.quantize(Decimal("0.01")),
        last_activity_at=matching_recs[0][0].created_at,
        risk_indicator=_compute_supplier_indicator(len(matching_recs), flagged, total_disc),
    )

    monthly_trend = [
        SupplierMonthlyTrend(
            month=m,
            reconciliations=vals["reconciliations"],
            invoice_value=vals["invoice_value"].quantize(Decimal("0.01")),
            discrepancy_value=vals["discrepancy_value"].quantize(Decimal("0.01")),
        )
        for m, vals in sorted(monthly_map.items())
    ]

    return SupplierDetailOut(
        summary=summary,
        outcome_distribution=[
            OutcomeBucket(outcome=k, count=outcome_counts.get(k, 0)) for k in OUTCOME_ORDER
        ],
        discrepancy_breakdown=breakdown,
        monthly_trend=monthly_trend,
        transactions=txs,
        recent_audit_activity=audits,
    )


def get_enriched_approval_queue(
    db: Session,
    organization_id: UUID | None,
    status_filter: str | None = None,
    outcome_filter: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ApprovalQueueItemOut]:
    """Return approval queue enriched with supplier, invoice, value, and outcome."""
    query = (
        select(Approval)
        .join(Reconciliation)
        .options(selectinload(Approval.reconciliation))
        .order_by(Approval.created_at.desc())
    )
    if organization_id is not None:
        query = query.where(Reconciliation.organization_id == organization_id)
    if status_filter:
        query = query.where(Approval.decision == status_filter.lower())
    if outcome_filter:
        query = query.where(Reconciliation.outcome == outcome_filter.upper())

    approvals = list(db.scalars(query).all())
    doc_cache: dict[str, Document | None] = {}
    results: list[ApprovalQueueItemOut] = []

    search_q = (search or "").strip().lower()
    for app_row in approvals:
        rec = app_row.reconciliation
        _, s_name, _, inv_no = _extract_supplier_identity(db, rec, doc_cache)
        if search_q:
            haystack = f"{s_name or ''} {inv_no or ''} {rec.id}".lower()
            if search_q not in haystack:
                continue
        results.append(
            ApprovalQueueItemOut(
                id=app_row.id,
                reconciliation_id=rec.id,
                decision=app_row.decision,
                notes=app_row.notes,
                decided_at=app_row.decided_at,
                created_at=app_row.created_at,
                invoice_number=inv_no,
                supplier_name=s_name,
                transaction_value=Decimal(rec.invoice_total_amount or ZERO).quantize(Decimal("0.01")),
                discrepancy_amount=Decimal(rec.discrepancy_amount or ZERO).quantize(Decimal("0.01")),
                outcome=rec.outcome,
                risk_level=rec.risk_level,
                reviewed_by=rec.reviewed_by,
            )
        )

    return results[offset : offset + limit]
