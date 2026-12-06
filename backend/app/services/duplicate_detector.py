"""Evidence-based duplicate invoice detection service.

Uses multiple independent deterministic signals (GSTIN, normalized invoice
numbers, dates, Decimal totals, PO references, line-item token overlap, and
SHA-256 checksums) within a single organization. Never auto-rejects invoices
and never marks uncertain matches as confirmed duplicates.
"""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Document
from app.schemas.intelligence import DuplicateFindingOut

ZERO = Decimal("0.00")


def _d(val: object) -> Decimal:
    if val is None or val == "":
        return ZERO
    try:
        return Decimal(str(val).replace(",", "").strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return ZERO


def _norm_inv(val: str | None) -> str:
    if not val:
        return ""
    return re.sub(r"[^A-Z0-9]", "", val.upper())


def _norm_inv_loose(val: str | None) -> str:
    """Normalize formatting differences such as leading zeros (INV-0042 -> INV42)."""
    compact = _norm_inv(val)
    if not compact:
        return ""
    return re.sub(r"([A-Z]+)0+([1-9][0-9]*)", r"\1\2", compact)


def _item_tokens(payload: dict) -> set[str]:
    tokens: set[str] = set()
    for item in payload.get("items") or []:
        desc = str(item.get("description") or "").lower()
        for tok in re.findall(r"[a-z0-9]+", desc):
            if len(tok) >= 2:
                tokens.add(tok)
    return tokens


def detect_duplicate_invoices(
    db: Session,
    organization_id: UUID | None,
) -> list[DuplicateFindingOut]:
    """Detect possible duplicate invoices scoped strictly to one organization."""
    query = (
        select(Document)
        .options(selectinload(Document.extraction))
        .where(Document.category.in_(["INVOICE", "SUPPLIER_INVOICE"]))
        .order_by(Document.created_at.asc())
    )
    if organization_id is not None:
        query = query.where(Document.organization_id == organization_id)

    docs = list(db.scalars(query).all())
    findings: list[DuplicateFindingOut] = []
    now = datetime.now(timezone.utc)

    for i in range(len(docs)):
        doc_a = docs[i]
        ext_a = (doc_a.extraction.extracted_data if doc_a.extraction else None) or {}
        sup_a = ext_a.get("supplier") or {}
        inv_a = ext_a.get("invoice") or {}
        tot_a = _d((ext_a.get("totals") or {}).get("grand_total"))
        gstin_a = str(sup_a.get("gstin") or "").strip().upper()
        inv_no_a = str(inv_a.get("invoice_number") or "").strip()
        po_a = _norm_inv(inv_a.get("purchase_order_number"))
        date_a = str(inv_a.get("invoice_date") or "").strip()
        toks_a = _item_tokens(ext_a)

        for j in range(i + 1, len(docs)):
            doc_b = docs[j]
            ext_b = (doc_b.extraction.extracted_data if doc_b.extraction else None) or {}
            sup_b = ext_b.get("supplier") or {}
            inv_b = ext_b.get("invoice") or {}
            tot_b = _d((ext_b.get("totals") or {}).get("grand_total"))
            gstin_b = str(sup_b.get("gstin") or "").strip().upper()
            inv_no_b = str(inv_b.get("invoice_number") or "").strip()
            po_b = _norm_inv(inv_b.get("purchase_order_number"))
            date_b = str(inv_b.get("invoice_date") or "").strip()
            toks_b = _item_tokens(ext_b)

            same_checksum = bool(doc_a.sha256_checksum and doc_a.sha256_checksum == doc_b.sha256_checksum)

            # Prevent false positives across distinct suppliers unless identical file bytes
            if gstin_a and gstin_b and gstin_a != gstin_b and not same_checksum:
                continue

            signals: list[str] = []
            reasons: list[str] = []
            score = 0

            if same_checksum:
                score += 35
                signals.append("SAME_FILE_CHECKSUM")
                reasons.append("Uploaded files have identical SHA-256 checksums.")

            if gstin_a and gstin_b and gstin_a == gstin_b:
                score += 20
                signals.append("SAME_SUPPLIER_GSTIN")
                reasons.append(f"Both invoices share supplier GSTIN {gstin_a}.")

            norm_a, norm_b = _norm_inv(inv_no_a), _norm_inv(inv_no_b)
            loose_a, loose_b = _norm_inv_loose(inv_no_a), _norm_inv_loose(inv_no_b)
            same_inv_no = False
            if norm_a and norm_b and norm_a == norm_b:
                same_inv_no = True
                score += 35
                signals.append("SAME_NORMALIZED_INVOICE_NUMBER")
                reasons.append(f"Normalized invoice number matches ('{inv_no_a}' vs '{inv_no_b}').")
            elif loose_a and loose_b and loose_a == loose_b:
                same_inv_no = True
                score += 30
                signals.append("FORMATTING_VARIANT_INVOICE_NUMBER")
                reasons.append(
                    f"Invoice numbers match after formatting/zero normalization ('{inv_no_a}' vs '{inv_no_b}')."
                )

            if date_a and date_b and date_a == date_b:
                score += 10
                signals.append("SAME_INVOICE_DATE")
                reasons.append(f"Same invoice date ({date_a}).")

            same_total = tot_a > ZERO and tot_a == tot_b
            if same_total:
                score += 20
                signals.append("SAME_INVOICE_TOTAL")
                reasons.append(f"Identical invoice grand total (INR {tot_a}).")

            same_po = bool(po_a and po_b and po_a == po_b)
            if same_po:
                score += 15
                signals.append("SAME_PO_REFERENCE")
                reasons.append(f"Same PO reference ({inv_a.get('purchase_order_number')}).")

            if toks_a and toks_b:
                jaccard = len(toks_a & toks_b) / len(toks_a | toks_b)
                if jaccard >= 0.70:
                    score += 15
                    signals.append("SIMILAR_LINE_ITEMS")
                    reasons.append(f"Line-item descriptions overlap strongly ({jaccard:.0%}).")

            # False-positive guard: require checksum, matching invoice number, or
            # strong financial/content overlap (same total + PO/date/line items >= 50)
            qualifies = (
                same_checksum
                or (same_inv_no and score >= 35)
                or (same_total and (same_po or "SIMILAR_LINE_ITEMS" in signals) and score >= 50)
            )
            if not qualifies:
                continue

            if score >= 80 or (same_checksum and same_inv_no):
                confidence = "EXACT_DUPLICATE_SIGNAL"
            elif score >= 60:
                confidence = "HIGH_SIMILARITY"
            else:
                confidence = "POSSIBLE_DUPLICATE"

            findings.append(
                DuplicateFindingOut(
                    pair_key=f"{doc_a.id}:{doc_b.id}",
                    primary_document_id=doc_a.id,
                    duplicate_document_id=doc_b.id,
                    primary_filename=doc_a.original_filename,
                    duplicate_filename=doc_b.original_filename,
                    supplier_name=sup_a.get("name") or sup_b.get("name"),
                    supplier_gstin=gstin_a or gstin_b or None,
                    primary_invoice_number=inv_no_a or None,
                    duplicate_invoice_number=inv_no_b or None,
                    primary_total=tot_a,
                    duplicate_total=tot_b,
                    confidence_category=confidence,
                    signal_score=min(score, 100),
                    signals=signals,
                    reasons=reasons,
                    requires_human_review=True,
                    detected_at=now,
                )
            )

    findings.sort(key=lambda f: f.signal_score, reverse=True)
    return findings
