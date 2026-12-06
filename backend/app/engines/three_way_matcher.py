"""Three-Way Financial Reconciliation Engine (PO vs GRN vs Supplier GST Invoice).

Architecture:
- Superlinked SIE (`Snowflake/snowflake-arctic-embed-l-v2.0` + `Qwen/Qwen3-Reranker-0.6B`)
  suggests semantic product-description matches when descriptions differ.
- Deterministic Python `Decimal` arithmetic performs ALL quantity, price, GST,
  taxable amount, and grand-total verification.
- SIE never independently approves payments or declares confirmed fraud.
"""

import math
import re
import time
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from app.ai.sie_client import BaseSIEClient, get_sie_client

ZERO = Decimal("0.00")
HUNDRED = Decimal("100.00")


def _d(val: Any, default: Decimal | None = None) -> Decimal | None:
    if val is None or val == "":
        return default
    try:
        return Decimal(str(val).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return default


def _norm(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _token_jaccard(a: str, b: str) -> float:
    ta = set(_norm(a).split())
    tb = set(_norm(b).split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


@dataclass
class ThreeWayFinding:
    category: str
    severity: str
    field_name: str
    expected_value: str
    actual_value: str
    variance_amount: Decimal
    explanation: str
    source_references: dict[str, Any] = field(default_factory=dict)


@dataclass
class ThreeWayResult:
    outcome: str
    status: str
    risk_level: str
    risk_score: Decimal
    po_total_amount: Decimal
    invoice_total_amount: Decimal
    discrepancy_amount: Decimal
    summary: str
    line_item_matches: list[dict[str, Any]] = field(default_factory=list)
    findings: list[ThreeWayFinding] = field(default_factory=list)
    sie_provider: str | None = None
    sie_embed_model: str | None = None
    sie_rerank_model: str | None = None
    processing_duration_ms: int = 0


def _match_item_to_pool(
    query_item: dict[str, Any],
    pool: list[dict[str, Any]],
    used_indices: set[int],
    sie_client: BaseSIEClient | None,
    use_sie: bool,
) -> tuple[int | None, str, float, bool, str]:
    """Match a line item against a candidate pool without relying on row position.

    Returns: (matched_idx, method, score, is_uncertain, explanation)
    """
    q_desc = str(query_item.get("description") or "").strip()
    q_hsn = str(query_item.get("hsn_sac_code") or "").strip()
    q_norm = _norm(q_desc)

    available = [(idx, item) for idx, item in enumerate(pool) if idx not in used_indices]
    if not available or not q_norm:
        return None, "unmatched", 0.0, False, "No candidate items available."

    # 1. Exact normalized description match
    for idx, item in available:
        if _norm(item.get("description")) == q_norm:
            return idx, "exact_description", 1.0, False, "Exact product description match."

    # 2. HSN/SAC + strong token overlap
    if q_hsn:
        for idx, item in available:
            if str(item.get("hsn_sac_code") or "").strip() == q_hsn:
                jacc = _token_jaccard(q_desc, str(item.get("description") or ""))
                if jacc >= 0.45:
                    return idx, "hsn_and_tokens", round(jacc, 4), False, (
                        f"Matched via identical HSN/SAC ({q_hsn}) and token overlap ({jacc:.2f})."
                    )

    # 3. SIE Semantic Embeddings + Reranking (for differing equivalent descriptions)
    if use_sie and sie_client is not None:
        cand_texts = [str(item.get("description") or "") for _, item in available]
        try:
            vectors = sie_client.embed([q_desc, *cand_texts])
            q_vec = vectors[0]
            cand_vecs = vectors[1:]
            cos_scores = [
                (pos, _cosine(q_vec, c_vec)) for pos, c_vec in enumerate(cand_vecs)
            ]
            cos_scores.sort(key=lambda x: x[1], reverse=True)
            best_pos, best_cos = cos_scores[0]

            # Rerank top candidates using SIE Qwen3-Reranker-0.6B when available
            rerank_score: float | None = None
            try:
                reranked = sie_client.rerank(query=q_desc, candidates=cand_texts, top_k=3)
                if reranked:
                    best_pos = int(reranked[0]["index"])
                    rerank_score = float(reranked[0]["score"])
            except Exception:
                rerank_score = None

            effective_score = rerank_score if rerank_score is not None else best_cos
            matched_idx = available[best_pos][0]
            matched_desc = cand_texts[best_pos]

            # If HSN is present on both and differs, treat as uncertain even with high semantic score
            cand_hsn = str(pool[matched_idx].get("hsn_sac_code") or "").strip()
            hsn_conflict = bool(q_hsn and cand_hsn and q_hsn != cand_hsn)

            if effective_score >= 0.65 and not hsn_conflict:
                return matched_idx, "sie_semantic", round(effective_score, 4), False, (
                    f"AI semantic match ('{q_desc}' <-> '{matched_desc}', score={effective_score:.2f})."
                )
            if effective_score >= 0.40 or (best_cos >= 0.55):
                return matched_idx, "sie_semantic_uncertain", round(effective_score, 4), True, (
                    f"Uncertain AI semantic match ('{q_desc}' <-> '{matched_desc}', "
                    f"score={effective_score:.2f}); human verification required."
                )
        except Exception:
            # Fall back to deterministic token similarity if SIE fails transiently
            pass

    # 4. Deterministic token fallback (independent of SIE)
    best_idx = None
    best_jacc = 0.0
    for idx, item in available:
        jacc = _token_jaccard(q_desc, str(item.get("description") or ""))
        if jacc > best_jacc:
            best_jacc = jacc
            best_idx = idx
    if best_idx is not None and best_jacc >= 0.55:
        return best_idx, "token_similarity", round(best_jacc, 4), False, (
            f"Deterministic token match (Jaccard={best_jacc:.2f})."
        )
    if best_idx is not None and best_jacc >= 0.40:
        return best_idx, "token_uncertain", round(best_jacc, 4), True, (
            f"Low-confidence token match (Jaccard={best_jacc:.2f}); human verification required."
        )

    return None, "unmatched", 0.0, False, f"No matching item found for '{q_desc}'."


def reconcile_three_way(
    po_data: dict[str, Any] | None,
    grn_data: dict[str, Any] | None,
    invoice_data: dict[str, Any] | None,
    *,
    source_refs: dict[str, Any] | None = None,
    duplicate_invoice_count: int = 0,
    sie_client: BaseSIEClient | None = None,
    use_sie: bool = True,
    price_tolerance_pct: Decimal = Decimal("1.00"),
    qty_tolerance_pct: Decimal = Decimal("0.00"),
    amount_tolerance_inr: Decimal = Decimal("1.00"),
) -> ThreeWayResult:
    """Execute deterministic + SIE-assisted three-way reconciliation."""
    started = time.perf_counter()
    refs = dict(source_refs or {})
    if po_data and not refs.get("po_number"):
        po_ref = (po_data.get("purchase_order") or {}).get("po_number")
        if po_ref:
            refs["po_number"] = str(po_ref)
    if invoice_data and not refs.get("invoice_number"):
        inv_ref = (invoice_data.get("invoice") or {}).get("invoice_number")
        if inv_ref:
            refs["invoice_number"] = str(inv_ref)
    findings: list[ThreeWayFinding] = []
    line_item_matches: list[dict[str, Any]] = []
    risk_score = ZERO

    active_sie = (sie_client or get_sie_client()) if use_sie else None
    sie_provider = active_sie.provider_name if active_sie else "DISABLED"
    sie_embed_model = getattr(active_sie, "embed_model", None) if active_sie else None
    sie_rerank_model = getattr(active_sie, "rerank_model", None) if active_sie else None

    inv_totals = (invoice_data or {}).get("totals", {})
    po_totals = (po_data or {}).get("totals", {})
    inv_total = (_d(inv_totals.get("grand_total"), ZERO) or ZERO).quantize(Decimal("0.01"))
    po_total = (_d(po_totals.get("grand_total"), ZERO) or ZERO).quantize(Decimal("0.01"))

    # A. Document completeness checks
    present_docs = sum(1 for d in (po_data, grn_data, invoice_data) if d is not None)
    if invoice_data is None or present_docs < 2:
        findings.append(
            ThreeWayFinding(
                category="insufficient_documents",
                severity="high",
                field_name="documents",
                expected_value="PO, GRN, and Supplier Invoice",
                actual_value=f"{present_docs} document(s) provided",
                variance_amount=inv_total,
                explanation="Three-way matching requires at least a Supplier Invoice and PO or GRN.",
                source_references=refs,
            )
        )
        return ThreeWayResult(
            outcome="INSUFFICIENT_DOCUMENTS",
            status="flagged",
            risk_level="high",
            risk_score=Decimal("50.00"),
            po_total_amount=po_total,
            invoice_total_amount=inv_total,
            discrepancy_amount=inv_total,
            summary="Insufficient documents for three-way reconciliation.",
            line_item_matches=[],
            findings=findings,
            sie_provider=sie_provider,
            sie_embed_model=sie_embed_model,
            sie_rerank_model=sie_rerank_model,
            processing_duration_ms=max(1, int((time.perf_counter() - started) * 1000)),
        )

    if duplicate_invoice_count > 0:
        risk_score += Decimal("50.00")
        inv_no = (invoice_data.get("invoice") or {}).get("invoice_number") or "Unknown"
        findings.append(
            ThreeWayFinding(
                category="duplicate_invoice",
                severity="critical",
                field_name="invoice.invoice_number",
                expected_value="Unique invoice reference",
                actual_value=str(inv_no),
                variance_amount=inv_total,
                explanation=(
                    f"Potential duplicate invoice risk indicator: '{inv_no}' matches "
                    f"{duplicate_invoice_count} existing record(s)."
                ),
                source_references=refs,
            )
        )

    if po_data is None:
        risk_score += Decimal("35.00")
        findings.append(
            ThreeWayFinding(
                category="missing_po",
                severity="high",
                field_name="purchase_order",
                expected_value="Linked Purchase Order",
                actual_value="Missing",
                variance_amount=inv_total,
                explanation="No Purchase Order linked; ordered quantities and unit prices cannot be verified.",
                source_references=refs,
            )
        )

    if grn_data is None:
        risk_score += Decimal("25.00")
        findings.append(
            ThreeWayFinding(
                category="missing_grn",
                severity="high",
                field_name="goods_receipt",
                expected_value="Linked Goods Receipt Note",
                actual_value="Missing",
                variance_amount=ZERO,
                explanation="No Goods Receipt Note linked; physical delivery quantities cannot be verified.",
                source_references=refs,
            )
        )

    # B. Document-level identity & reference matching
    inv_sup = invoice_data.get("supplier") or {}
    po_sup = (po_data or {}).get("supplier") or {}
    grn_sup = (grn_data or {}).get("supplier") or {}

    inv_gstin = (inv_sup.get("gstin") or "").strip().upper()
    po_gstin = (po_sup.get("gstin") or "").strip().upper()
    if inv_gstin and po_gstin and inv_gstin != po_gstin:
        risk_score += Decimal("30.00")
        findings.append(
            ThreeWayFinding(
                category="gstin_mismatch",
                severity="high",
                field_name="supplier.gstin",
                expected_value=po_gstin,
                actual_value=inv_gstin,
                variance_amount=ZERO,
                explanation=f"Invoice GSTIN ({inv_gstin}) does not match PO GSTIN ({po_gstin}).",
                source_references=refs,
            )
        )

    inv_po_ref = (invoice_data.get("invoice") or {}).get("purchase_order_number")
    po_num = ((po_data or {}).get("purchase_order") or {}).get("po_number")
    if inv_po_ref and po_num and inv_po_ref.strip().upper() != po_num.strip().upper():
        has_uncertain_match = True
        risk_score += Decimal("20.00")
        findings.append(
            ThreeWayFinding(
                category="po_reference_mismatch",
                severity="medium",
                field_name="invoice.purchase_order_number",
                expected_value=str(po_num),
                actual_value=str(inv_po_ref),
                variance_amount=ZERO,
                explanation=f"Invoice references PO '{inv_po_ref}', expected '{po_num}'.",
                source_references=refs,
            )
        )

    # C. Line-item semantic & deterministic matching
    po_items: list[dict[str, Any]] = list((po_data or {}).get("items") or [])
    grn_items: list[dict[str, Any]] = list((grn_data or {}).get("items") or [])
    inv_items: list[dict[str, Any]] = list(invoice_data.get("items") or [])

    # Detect duplicate line items inside the invoice
    seen_inv_keys: dict[str, int] = {}
    for idx, item in enumerate(inv_items):
        key = _norm(item.get("description"))
        if key:
            if key in seen_inv_keys:
                risk_score += Decimal("15.00")
                findings.append(
                    ThreeWayFinding(
                        category="duplicate_line_item",
                        severity="medium",
                        field_name=f"items[{idx}].description",
                        expected_value="Unique line item",
                        actual_value=str(item.get("description")),
                        variance_amount=_d(item.get("total"), ZERO) or ZERO,
                        explanation=f"Duplicate line item '{item.get('description')}' appears multiple times in invoice.",
                        source_references=refs,
                    )
                )
            seen_inv_keys[key] = idx

    used_po: set[int] = set()
    used_grn: set[int] = set()
    has_partial_delivery = False
    has_partial_invoicing = False
    has_uncertain_match = any(f.category == "po_reference_mismatch" for f in findings)
    has_within_tolerance = False
    has_hard_mismatch = any(f.category == "gstin_mismatch" for f in findings)

    for inv_idx, inv_item in enumerate(inv_items):
        po_idx, po_method, po_score, po_uncertain, po_expl = (
            _match_item_to_pool(inv_item, po_items, used_po, active_sie, use_sie)
            if po_items
            else (None, "no_po_items", 0.0, False, "No PO line items.")
        )
        if po_idx is not None:
            used_po.add(po_idx)

        grn_idx, grn_method, grn_score, grn_uncertain, grn_expl = (
            _match_item_to_pool(inv_item, grn_items, used_grn, active_sie, use_sie)
            if grn_items
            else (None, "no_grn_items", 0.0, False, "No GRN line items.")
        )
        if grn_idx is not None:
            used_grn.add(grn_idx)

        po_item = po_items[po_idx] if po_idx is not None else None
        grn_item = grn_items[grn_idx] if grn_idx is not None else None

        inv_qty = _d(inv_item.get("quantity"))
        po_qty = _d(po_item.get("quantity")) if po_item else None
        grn_qty = (
            _d(grn_item.get("accepted_quantity")) or _d(grn_item.get("received_quantity"))
            if grn_item
            else None
        )

        inv_price = _d(inv_item.get("unit_price"))
        po_price = _d(po_item.get("unit_price")) if po_item else None
        inv_gst = _d(inv_item.get("gst_rate"))
        po_gst = _d(po_item.get("gst_rate")) if po_item else None
        inv_uom = _norm(inv_item.get("unit"))
        po_uom = _norm(po_item.get("unit")) if po_item else ""
        inv_hsn = str(inv_item.get("hsn_sac_code") or "").strip()
        po_hsn = str(po_item.get("hsn_sac_code") or "").strip() if po_item else ""

        item_status = "MATCHED"
        if (inv_qty is not None and inv_qty < ZERO) or (inv_price is not None and inv_price < ZERO):
            has_hard_mismatch = True
            item_status = "MISMATCHED"
            risk_score += Decimal("30.00")
            findings.append(
                ThreeWayFinding(
                    category="invalid_negative_value",
                    severity="high",
                    field_name=f"items[{inv_idx}]",
                    expected_value=">= 0",
                    actual_value=f"qty={inv_qty}, unit_price={inv_price}",
                    variance_amount=ZERO,
                    explanation=f"Negative quantity or unit price detected on '{inv_item.get('description')}'.",
                    source_references=refs,
                )
            )

        if inv_uom and po_uom and inv_uom != po_uom:
            has_uncertain_match = True
            if item_status == "MATCHED":
                item_status = "NEEDS_REVIEW"
            risk_score += Decimal("15.00")
            findings.append(
                ThreeWayFinding(
                    category="uom_mismatch",
                    severity="medium",
                    field_name=f"items[{inv_idx}].unit",
                    expected_value=str(po_item.get("unit")) if po_item else po_uom,
                    actual_value=str(inv_item.get("unit")),
                    variance_amount=ZERO,
                    explanation=f"Unit of measure mismatch for '{inv_item.get('description')}': PO={po_uom}, Invoice={inv_uom}.",
                    source_references=refs,
                )
            )

        if inv_hsn and po_hsn and inv_hsn != po_hsn:
            has_uncertain_match = True
            if item_status == "MATCHED":
                item_status = "NEEDS_REVIEW"
            risk_score += Decimal("15.00")
            findings.append(
                ThreeWayFinding(
                    category="hsn_mismatch",
                    severity="medium",
                    field_name=f"items[{inv_idx}].hsn_sac_code",
                    expected_value=po_hsn,
                    actual_value=inv_hsn,
                    variance_amount=ZERO,
                    explanation=f"HSN/SAC code mismatch for '{inv_item.get('description')}': PO={po_hsn}, Invoice={inv_hsn}.",
                    source_references=refs,
                )
            )
        if po_uncertain or grn_uncertain:
            has_uncertain_match = True
            item_status = "NEEDS_REVIEW"
            risk_score += Decimal("15.00")
            findings.append(
                ThreeWayFinding(
                    category="uncertain_semantic_match",
                    severity="medium",
                    field_name=f"items[{inv_idx}].description",
                    expected_value=str((po_item or grn_item or {}).get("description") or ""),
                    actual_value=str(inv_item.get("description") or ""),
                    variance_amount=ZERO,
                    explanation=po_expl if po_uncertain else grn_expl,
                    source_references=refs,
                )
            )

        if po_data is not None and po_items and po_item is None:
            has_hard_mismatch = True
            item_status = "MISMATCHED"
            risk_score += Decimal("25.00")
            findings.append(
                ThreeWayFinding(
                    category="unmatched_invoice_item",
                    severity="high",
                    field_name=f"items[{inv_idx}].description",
                    expected_value="Present in PO",
                    actual_value=str(inv_item.get("description") or "Unknown"),
                    variance_amount=_d(inv_item.get("total"), ZERO) or ZERO,
                    explanation=f"Invoice item '{inv_item.get('description')}' has no matching item in Purchase Order.",
                    source_references=refs,
                )
            )

        if grn_data is not None and grn_items and grn_item is None:
            has_hard_mismatch = True
            item_status = "MISMATCHED"
            risk_score += Decimal("25.00")
            findings.append(
                ThreeWayFinding(
                    category="missing_in_grn",
                    severity="high",
                    field_name=f"items[{inv_idx}].description",
                    expected_value="Received in GRN",
                    actual_value="Not found in GRN",
                    variance_amount=_d(inv_item.get("total"), ZERO) or ZERO,
                    explanation=f"Billed item '{inv_item.get('description')}' was not found in Goods Receipt Note.",
                    source_references=refs,
                )
            )

        # Deterministic quantity checks
        if inv_qty is not None and grn_qty is not None:
            qty_diff = inv_qty - grn_qty
            allowed_qty = (grn_qty * qty_tolerance_pct / HUNDRED) if grn_qty > ZERO else ZERO
            if qty_diff > allowed_qty:
                has_hard_mismatch = True
                item_status = "MISMATCHED"
                risk_score += Decimal("30.00")
                est_var = (qty_diff * (inv_price or ZERO)).quantize(Decimal("0.01"))
                findings.append(
                    ThreeWayFinding(
                        category="quantity_exceeds_grn",
                        severity="high",
                        field_name=f"items[{inv_idx}].quantity",
                        expected_value=str(grn_qty),
                        actual_value=str(inv_qty),
                        variance_amount=est_var,
                        explanation=(
                            f"Invoiced quantity ({inv_qty}) for '{inv_item.get('description')}' "
                            f"exceeds GRN accepted quantity ({grn_qty})."
                        ),
                        source_references=refs,
                    )
                )
            elif qty_diff < ZERO:
                has_partial_invoicing = True
                if item_status == "MATCHED":
                    item_status = "PARTIALLY_MATCHED"
                findings.append(
                    ThreeWayFinding(
                        category="partial_invoicing",
                        severity="low",
                        field_name=f"items[{inv_idx}].quantity",
                        expected_value=str(grn_qty),
                        actual_value=str(inv_qty),
                        variance_amount=ZERO,
                        explanation=(
                            f"Partial invoicing: invoiced {inv_qty} of {grn_qty} received for "
                            f"'{inv_item.get('description')}'."
                        ),
                        source_references=refs,
                    )
                )

        if po_qty is not None and grn_qty is not None and grn_qty < po_qty:
            has_partial_delivery = True
            if item_status == "MATCHED":
                item_status = "PARTIALLY_MATCHED"
            findings.append(
                ThreeWayFinding(
                    category="partial_delivery",
                    severity="low",
                    field_name=f"items[{inv_idx}].quantity",
                    expected_value=str(po_qty),
                    actual_value=str(grn_qty),
                    variance_amount=ZERO,
                    explanation=(
                        f"Partial delivery: GRN received {grn_qty} of {po_qty} ordered for "
                        f"'{inv_item.get('description')}'."
                    ),
                    source_references=refs,
                )
            )

        # Deterministic unit price check
        if inv_price is not None and po_price is not None and inv_price != po_price:
            price_diff = abs(inv_price - po_price)
            allowed_price = (po_price * price_tolerance_pct / HUNDRED).quantize(Decimal("0.01"))
            est_var = (price_diff * (inv_qty or Decimal("1"))).quantize(Decimal("0.01"))
            if price_diff <= allowed_price:
                has_within_tolerance = True
                if item_status == "MATCHED":
                    item_status = "MATCHED_WITH_TOLERANCE"
            else:
                has_hard_mismatch = True
                item_status = "MISMATCHED"
                risk_score += Decimal("25.00")
                findings.append(
                    ThreeWayFinding(
                        category="price_mismatch",
                        severity="high",
                        field_name=f"items[{inv_idx}].unit_price",
                        expected_value=str(po_price),
                        actual_value=str(inv_price),
                        variance_amount=est_var,
                        explanation=(
                            f"Unit price mismatch for '{inv_item.get('description')}': "
                            f"PO={po_price}, Invoice={inv_price}."
                        ),
                        source_references=refs,
                    )
                )

        # Deterministic GST rate check
        if inv_gst is not None and po_gst is not None and inv_gst != po_gst:
            has_hard_mismatch = True
            item_status = "MISMATCHED"
            risk_score += Decimal("20.00")
            findings.append(
                ThreeWayFinding(
                    category="gst_rate_mismatch",
                    severity="high",
                    field_name=f"items[{inv_idx}].gst_rate",
                    expected_value=f"{po_gst}%",
                    actual_value=f"{inv_gst}%",
                    variance_amount=ZERO,
                    explanation=(
                        f"GST rate mismatch for '{inv_item.get('description')}': "
                        f"PO={po_gst}%, Invoice={inv_gst}%."
                    ),
                    source_references=refs,
                )
            )

        line_item_matches.append(
            {
                "invoice_item_index": inv_idx,
                "invoice_description": inv_item.get("description"),
                "po_description": po_item.get("description") if po_item else None,
                "grn_description": grn_item.get("description") if grn_item else None,
                "match_method": po_method,
                "semantic_score": po_score,
                "uncertain": po_uncertain or grn_uncertain,
                "po_quantity": str(po_qty) if po_qty is not None else None,
                "grn_quantity": str(grn_qty) if grn_qty is not None else None,
                "invoice_quantity": str(inv_qty) if inv_qty is not None else None,
                "po_unit_price": str(po_price) if po_price is not None else None,
                "invoice_unit_price": str(inv_price) if inv_price is not None else None,
                "po_gst_rate": str(po_gst) if po_gst is not None else None,
                "invoice_gst_rate": str(inv_gst) if inv_gst is not None else None,
                "status": item_status,
                "explanation": po_expl,
            }
        )

    # Check PO items missing from Invoice
    for po_idx, po_item in enumerate(po_items):
        if po_idx not in used_po:
            has_partial_invoicing = True
            findings.append(
                ThreeWayFinding(
                    category="missing_invoice_item",
                    severity="low",
                    field_name=f"po.items[{po_idx}]",
                    expected_value=str(po_item.get("description") or ""),
                    actual_value="Not invoiced",
                    variance_amount=ZERO,
                    explanation=f"PO item '{po_item.get('description')}' has not been billed on this invoice.",
                    source_references=refs,
                )
            )

    # D. Document-level totals & GST consistency checks (Decimal)
    inv_sub = _d(inv_totals.get("subtotal"))
    inv_tax = _d(inv_totals.get("total_tax"))
    inv_disc = _d(inv_totals.get("total_discount"), ZERO) or ZERO
    inv_round = _d(inv_totals.get("round_off"), ZERO) or ZERO
    if inv_total < ZERO or (inv_sub is not None and inv_sub < ZERO) or (inv_tax is not None and inv_tax < ZERO):
        has_hard_mismatch = True
        risk_score += Decimal("30.00")
        findings.append(
            ThreeWayFinding(
                category="invalid_negative_value",
                severity="high",
                field_name="totals",
                expected_value=">= 0.00",
                actual_value=f"subtotal={inv_sub}, tax={inv_tax}, grand_total={inv_total}",
                variance_amount=abs(inv_total),
                explanation="Negative monetary total detected in Supplier Invoice totals.",
                source_references=refs,
            )
        )
    if inv_sub is not None and inv_tax is not None:
        expected_inv_grand = (inv_sub - inv_disc + inv_tax + inv_round).quantize(Decimal("0.01"))
        if abs(expected_inv_grand - inv_total) > amount_tolerance_inr:
            has_hard_mismatch = True
            risk_score += Decimal("25.00")
            findings.append(
                ThreeWayFinding(
                    category="invoice_total_inconsistency",
                    severity="high",
                    field_name="totals.grand_total",
                    expected_value=str(expected_inv_grand),
                    actual_value=str(inv_total),
                    variance_amount=abs(expected_inv_grand - inv_total),
                    explanation=(
                        f"Invoice internal math mismatch: subtotal+tax+round_off={expected_inv_grand}, "
                        f"grand_total={inv_total}."
                    ),
                    source_references=refs,
                )
            )

    if po_data is not None and po_total > ZERO and inv_total != po_total:
        diff = abs(inv_total - po_total).quantize(Decimal("0.01"))
        allowed_amt = max(
            amount_tolerance_inr,
            (po_total * price_tolerance_pct / HUNDRED).quantize(Decimal("0.01")),
        )
        if diff <= allowed_amt and not has_hard_mismatch:
            has_within_tolerance = True
        elif not (has_partial_invoicing or has_partial_delivery) or inv_total > po_total:
            has_hard_mismatch = True
            risk_score += Decimal("25.00")
            findings.append(
                ThreeWayFinding(
                    category="total_amount_mismatch",
                    severity="high",
                    field_name="totals.grand_total",
                    expected_value=str(po_total),
                    actual_value=str(inv_total),
                    variance_amount=diff,
                    explanation=f"Invoice grand total ({inv_total}) differs from PO grand total ({po_total}) by {diff}.",
                    source_references=refs,
                )
            )

    # E. Final Outcome Classification
    if duplicate_invoice_count > 0 or po_data is None or grn_data is None or has_hard_mismatch:
        outcome = "MISMATCHED"
        status = "flagged"
    elif has_uncertain_match:
        outcome = "NEEDS_REVIEW"
        status = "flagged"
    elif has_partial_delivery or has_partial_invoicing:
        outcome = "PARTIALLY_MATCHED"
        status = "flagged"
    elif has_within_tolerance:
        outcome = "MATCHED_WITH_TOLERANCE"
        status = "matched"
    else:
        outcome = "MATCHED"
        status = "matched"

    discrepancy_amount = abs(inv_total - po_total).quantize(Decimal("0.01")) if po_data else inv_total
    capped_score = min(risk_score, Decimal("100.00")).quantize(Decimal("0.01"))
    if capped_score >= Decimal("60.00"):
        risk_level = "critical"
    elif capped_score >= Decimal("35.00"):
        risk_level = "high"
    elif capped_score >= Decimal("15.00"):
        risk_level = "medium"
    else:
        risk_level = "low"

    summary = (
        f"Outcome {outcome}: {len(line_item_matches)} invoice line(s) evaluated, "
        f"{len(findings)} discrepancy finding(s)."
    )

    return ThreeWayResult(
        outcome=outcome,
        status=status,
        risk_level=risk_level,
        risk_score=capped_score,
        po_total_amount=po_total,
        invoice_total_amount=inv_total,
        discrepancy_amount=discrepancy_amount,
        summary=summary,
        line_item_matches=line_item_matches,
        findings=findings,
        sie_provider=sie_provider,
        sie_embed_model=sie_embed_model,
        sie_rerank_model=sie_rerank_model,
        processing_duration_ms=max(1, int((time.perf_counter() - started) * 1000)),
    )
