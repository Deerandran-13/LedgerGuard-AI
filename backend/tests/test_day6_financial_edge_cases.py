from decimal import Decimal

from app.engines.three_way_matcher import reconcile_three_way


def _base_doc(
    supplier_name: str = "Bharat Precision Components",
    gstin: str = "27AABCB1234F1Z5",
    po_number: str = "PO-2026-001",
    inv_number: str = "INV-2026-001",
    items: list[dict] | None = None,
    subtotal: str = "10000.00",
    total_tax: str = "1800.00",
    cgst: str | None = None,
    sgst: str | None = None,
    igst: str | None = None,
    total_discount: str = "0.00",
    round_off: str = "0.00",
    grand_total: str = "11800.00",
) -> tuple[dict, dict, dict]:
    base_items = items or [
        {
            "description": "CNC Machined Steel Shaft",
            "hsn_sac_code": "7326",
            "quantity": "10",
            "unit": "PCS",
            "unit_price": "1000.00",
            "gst_rate": "18",
            "total": "11800.00",
        }
    ]
    po = {
        "document_type": "PO",
        "supplier": {"name": supplier_name, "gstin": gstin},
        "purchase_order": {"po_number": po_number},
        "items": [dict(i) for i in base_items],
        "totals": {
            "subtotal": subtotal,
            "total_tax": total_tax,
            "total_discount": total_discount,
            "round_off": round_off,
            "grand_total": grand_total,
        },
    }
    grn = {
        "document_type": "GRN",
        "supplier": {"name": supplier_name, "gstin": gstin},
        "purchase_order": {"po_number": po_number},
        "items": [
            {
                "description": i["description"],
                "hsn_sac_code": i.get("hsn_sac_code"),
                "received_quantity": i["quantity"],
                "accepted_quantity": i["quantity"],
                "unit": i.get("unit", "PCS"),
            }
            for i in base_items
        ],
    }
    inv_totals: dict[str, str] = {
        "subtotal": subtotal,
        "total_tax": total_tax,
        "total_discount": total_discount,
        "round_off": round_off,
        "grand_total": grand_total,
    }
    if cgst is not None:
        inv_totals["cgst"] = cgst
    if sgst is not None:
        inv_totals["sgst"] = sgst
    if igst is not None:
        inv_totals["igst"] = igst

    inv = {
        "document_type": "INVOICE",
        "supplier": {"name": supplier_name, "gstin": gstin},
        "invoice": {"invoice_number": inv_number, "purchase_order_number": po_number},
        "items": [dict(i) for i in base_items],
        "totals": inv_totals,
    }
    return po, grn, inv


# --- A. GST calculations ---


def test_gst_cgst_plus_sgst_and_igst_and_zero_gst() -> None:
    # 1. CGST + SGST (9% + 9% = 18%)
    po, grn, inv = _base_doc(cgst="900.00", sgst="900.00", total_tax="1800.00", grand_total="11800.00")
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "MATCHED"
    assert res.status == "matched"
    assert res.findings == []

    # 2. IGST (18%)
    po2, grn2, inv2 = _base_doc(igst="1800.00", total_tax="1800.00", grand_total="11800.00")
    res2 = reconcile_three_way(po2, grn2, inv2, use_sie=False)
    assert res2.outcome == "MATCHED"
    assert res2.status == "matched"

    # 3. Zero GST (0%)
    zero_items = [
        {
            "description": "Exempt Agricultural Produce",
            "hsn_sac_code": "1001",
            "quantity": "10",
            "unit": "KG",
            "unit_price": "500.00",
            "gst_rate": "0",
            "total": "5000.00",
        }
    ]
    po3, grn3, inv3 = _base_doc(items=zero_items, subtotal="5000.00", total_tax="0.00", grand_total="5000.00")
    res3 = reconcile_three_way(po3, grn3, inv3, use_sie=False)
    assert res3.outcome == "MATCHED"
    assert res3.discrepancy_amount == Decimal("0.00")


def test_gst_multiple_rates_decimal_rounding_and_mismatch() -> None:
    multi_items = [
        {
            "description": "Industrial Bearing 6205",
            "hsn_sac_code": "8482",
            "quantity": "3",
            "unit": "PCS",
            "unit_price": "333.33",
            "gst_rate": "18",
            "total": "1179.99",
        },
        {
            "description": "Packaging Carton Box",
            "hsn_sac_code": "4819",
            "quantity": "10",
            "unit": "PCS",
            "unit_price": "50.00",
            "gst_rate": "12",
            "total": "560.00",
        },
    ]
    # Subtotal = 999.99 + 500.00 = 1499.99; tax = 180.00 + 60.00 = 240.00; grand = 1739.99
    po, grn, inv = _base_doc(
        items=multi_items,
        subtotal="1499.99",
        total_tax="240.00",
        grand_total="1739.99",
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "MATCHED"
    assert res.status == "matched"

    # Taxable / grand total inconsistency inside invoice
    inv["totals"]["grand_total"] = "1899.99"
    res_bad = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res_bad.outcome == "MISMATCHED"
    assert res_bad.status == "flagged"
    cats = {f.category for f in res_bad.findings}
    assert "invoice_total_inconsistency" in cats
    assert "total_amount_mismatch" in cats
    for f in res_bad.findings:
        assert "invoice_number" in f.source_references


# --- B. Quantity and price verification ---


def test_quantity_and_price_scenarios() -> None:
    # Partial goods receipt (GRN 6 of PO 10, Invoice 6)
    po, grn, inv = _base_doc()
    grn["items"][0]["received_quantity"] = "6"
    grn["items"][0]["accepted_quantity"] = "6"
    inv["items"][0]["quantity"] = "6"
    inv["totals"]["subtotal"] = "6000.00"
    inv["totals"]["total_tax"] = "1080.00"
    inv["totals"]["grand_total"] = "7080.00"
    res_partial = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res_partial.outcome == "PARTIALLY_MATCHED"
    assert res_partial.status == "flagged"
    assert any(f.category == "partial_delivery" for f in res_partial.findings)

    # Invoice quantity > GRN received quantity
    po2, grn2, inv2 = _base_doc()
    grn2["items"][0]["accepted_quantity"] = "8"
    grn2["items"][0]["received_quantity"] = "8"
    res_over = reconcile_three_way(po2, grn2, inv2, use_sie=False)
    assert res_over.outcome == "MISMATCHED"
    over_f = next(f for f in res_over.findings if f.category == "quantity_exceeds_grn")
    assert over_f.expected_value == "8"
    assert over_f.actual_value == "10"
    assert over_f.variance_amount == Decimal("2000.00")

    # Invoice quantity < GRN received quantity (partial invoicing)
    po3, grn3, inv3 = _base_doc()
    inv3["items"][0]["quantity"] = "7"
    inv3["totals"]["subtotal"] = "7000.00"
    inv3["totals"]["total_tax"] = "1260.00"
    inv3["totals"]["grand_total"] = "8260.00"
    res_under = reconcile_three_way(po3, grn3, inv3, use_sie=False)
    assert res_under.outcome == "PARTIALLY_MATCHED"
    assert any(f.category == "partial_invoicing" for f in res_under.findings)

    # Decimal quantities + UOM mismatch
    dec_items = [
        {
            "description": "Copper Winding Wire",
            "hsn_sac_code": "7408",
            "quantity": "12.50",
            "unit": "KG",
            "unit_price": "800.00",
            "gst_rate": "18",
            "total": "11800.00",
        }
    ]
    po4, grn4, inv4 = _base_doc(items=dec_items)
    res_dec = reconcile_three_way(po4, grn4, inv4, use_sie=False)
    assert res_dec.outcome == "MATCHED"

    inv4["items"][0]["unit"] = "BOX"
    res_uom = reconcile_three_way(po4, grn4, inv4, use_sie=False)
    assert res_uom.outcome == "NEEDS_REVIEW"
    assert res_uom.status == "flagged"
    assert any(f.category == "uom_mismatch" for f in res_uom.findings)


# --- C. Document consistency ---


def test_document_consistency_edge_cases() -> None:
    po, grn, inv = _base_doc()

    # Missing PO
    res_no_po = reconcile_three_way(None, grn, inv, use_sie=False)
    assert res_no_po.outcome == "MISMATCHED"
    assert any(f.category == "missing_po" for f in res_no_po.findings)

    # Missing GRN
    res_no_grn = reconcile_three_way(po, None, inv, use_sie=False)
    assert res_no_grn.outcome == "MISMATCHED"
    assert any(f.category == "missing_grn" for f in res_no_grn.findings)

    # Incorrect PO reference
    po_ref_inv = _base_doc()[2]
    po_ref_inv["invoice"]["purchase_order_number"] = "PO-WRONG-999"
    res_po_ref = reconcile_three_way(po, grn, po_ref_inv, use_sie=False)
    assert res_po_ref.outcome == "NEEDS_REVIEW"
    assert res_po_ref.status == "flagged"
    assert any(f.category == "po_reference_mismatch" for f in res_po_ref.findings)

    # Supplier GSTIN mismatch
    gst_inv = _base_doc(gstin="29AABCU9603R1ZM")[2]
    res_gstin = reconcile_three_way(po, grn, gst_inv, use_sie=False)
    assert res_gstin.outcome == "MISMATCHED"
    assert any(f.category == "gstin_mismatch" for f in res_gstin.findings)

    # Duplicate invoice number
    res_dup = reconcile_three_way(po, grn, inv, duplicate_invoice_count=1, use_sie=False)
    assert res_dup.outcome == "MISMATCHED"
    assert any(f.category == "duplicate_invoice" for f in res_dup.findings)

    # HSN mismatch
    hsn_inv = _base_doc()[2]
    hsn_inv["items"][0]["hsn_sac_code"] = "9999"
    res_hsn = reconcile_three_way(po, grn, hsn_inv, use_sie=False)
    assert res_hsn.outcome == "NEEDS_REVIEW"
    assert any(f.category == "hsn_mismatch" for f in res_hsn.findings)


# --- D. Financial edge cases ---


def test_financial_edge_cases_zero_negative_large_small_discount_tolerance() -> None:
    # Zero-value line item (free sample)
    zero_val = [
        {
            "description": "Free Calibration Sample",
            "hsn_sac_code": "9031",
            "quantity": "1",
            "unit": "PCS",
            "unit_price": "0.00",
            "gst_rate": "0",
            "total": "0.00",
        }
    ]
    po0, grn0, inv0 = _base_doc(items=zero_val, subtotal="0.00", total_tax="0.00", grand_total="0.00")
    res0 = reconcile_three_way(po0, grn0, inv0, use_sie=False)
    assert res0.outcome == "MATCHED"

    # Negative values rejected
    po_neg, grn_neg, inv_neg = _base_doc()
    inv_neg["items"][0]["quantity"] = "-5"
    inv_neg["totals"]["grand_total"] = "-100.00"
    res_neg = reconcile_three_way(po_neg, grn_neg, inv_neg, use_sie=False)
    assert res_neg.outcome == "MISMATCHED"
    assert res_neg.status == "flagged"
    assert any(f.category == "invalid_negative_value" for f in res_neg.findings)

    # Very large monetary value (Rs 9,50,00,000.00) & very small decimal (0.05)
    large_items = [
        {
            "description": "Heavy Turbine Assembly",
            "hsn_sac_code": "8411",
            "quantity": "1",
            "unit": "SET",
            "unit_price": "95000000.00",
            "gst_rate": "18",
            "total": "112100000.00",
        },
        {
            "description": "Micro Washer",
            "hsn_sac_code": "7318",
            "quantity": "1",
            "unit": "PCS",
            "unit_price": "0.05",
            "gst_rate": "0",
            "total": "0.05",
        },
    ]
    po_lg, grn_lg, inv_lg = _base_doc(
        items=large_items,
        subtotal="95000000.05",
        total_tax="17100000.00",
        grand_total="112100000.05",
    )
    res_lg = reconcile_three_way(po_lg, grn_lg, inv_lg, use_sie=False)
    assert res_lg.outcome == "MATCHED"
    assert res_lg.invoice_total_amount == Decimal("112100000.05")

    # Discount before tax + rounding within configured tolerance (<= Rs 2.00)
    po_d, grn_d, inv_d = _base_doc(
        subtotal="10000.00",
        total_discount="500.00",
        total_tax="1710.00",
        round_off="0.40",
        grand_total="11210.40",
    )
    res_disc = reconcile_three_way(po_d, grn_d, inv_d, use_sie=False)
    assert res_disc.outcome == "MATCHED"

    # Tolerance boundary: Rs 1.50 round-off difference within Rs 2.00 -> MATCHED_WITH_TOLERANCE
    inv_d["totals"]["round_off"] = "1.90"
    inv_d["totals"]["grand_total"] = "11211.90"
    res_tol = reconcile_three_way(po_d, grn_d, inv_d, amount_tolerance_inr=Decimal("2.00"), use_sie=False)
    assert res_tol.outcome == "MATCHED_WITH_TOLERANCE"
    assert res_tol.status == "matched"

    # Beyond tolerance: Rs 150.00 overcharge -> MISMATCHED
    inv_d["totals"]["grand_total"] = "11360.40"
    res_over_tol = reconcile_three_way(po_d, grn_d, inv_d, amount_tolerance_inr=Decimal("2.00"), use_sie=False)
    assert res_over_tol.outcome == "MISMATCHED"
    assert res_over_tol.status == "flagged"
