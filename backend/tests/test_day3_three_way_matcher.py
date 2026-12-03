from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.sie_client import MockSIEClient
from app.db.models import Document, DocumentExtraction
from app.engines.three_way_matcher import reconcile_three_way


def _make_doc_pair(
    *,
    po_items: list[dict],
    grn_items: list[dict],
    inv_items: list[dict],
    po_total: str = "11800.00",
    inv_sub: str = "10000.00",
    inv_tax: str = "1800.00",
    inv_total: str = "11800.00",
    po_gstin: str = "27AABCB1234F1Z5",
    inv_gstin: str = "27AABCB1234F1Z5",
    po_no: str = "PO-2026-101",
    inv_po_no: str = "PO-2026-101",
    inv_no: str = "INV-2026-101",
):
    po = {
        "document_type": "PURCHASE_ORDER",
        "supplier": {"name": "Bharat Precision Pvt Ltd", "gstin": po_gstin},
        "purchase_order": {"po_number": po_no, "order_date": "2026-11-01"},
        "items": po_items,
        "totals": {"grand_total": po_total},
    }
    grn = {
        "document_type": "GOODS_RECEIPT_NOTE",
        "supplier": {"name": "Bharat Precision Pvt Ltd", "gstin": po_gstin},
        "goods_receipt": {"grn_number": "GRN-2026-101", "purchase_order_number": po_no},
        "items": grn_items,
    }
    inv = {
        "document_type": "SUPPLIER_INVOICE",
        "supplier": {"name": "Bharat Precision Pvt Ltd", "gstin": inv_gstin},
        "invoice": {
            "invoice_number": inv_no,
            "invoice_date": "2026-11-10",
            "purchase_order_number": inv_po_no,
        },
        "items": inv_items,
        "totals": {
            "subtotal": inv_sub,
            "total_discount": "0.00",
            "total_tax": inv_tax,
            "round_off": "0.00",
            "grand_total": inv_total,
        },
    }
    return po, grn, inv


def test_1_perfect_three_way_match_and_deterministic_independence() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "CNC Steel Shaft", "hsn_sac_code": "7326", "quantity": "10", "unit_price": "1000.00", "gst_rate": "18.00", "total": "11800.00"}],
        grn_items=[{"description": "CNC Steel Shaft", "received_quantity": "10", "accepted_quantity": "10"}],
        inv_items=[{"description": "CNC Steel Shaft", "hsn_sac_code": "7326", "quantity": "10", "unit_price": "1000.00", "gst_rate": "18.00", "total": "11800.00"}],
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "MATCHED"
    assert res.status == "matched"
    assert res.findings == []
    assert res.discrepancy_amount == Decimal("0.00")


def test_2_invoice_quantity_exceeds_received_quantity() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "Steel Bolt M10", "quantity": "10", "unit_price": "100.00", "gst_rate": "18.00"}],
        grn_items=[{"description": "Steel Bolt M10", "accepted_quantity": "6"}],
        inv_items=[{"description": "Steel Bolt M10", "quantity": "10", "unit_price": "100.00", "gst_rate": "18.00"}],
        po_total="1180.00", inv_sub="1000.00", inv_tax="180.00", inv_total="1180.00",
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "MISMATCHED"
    assert any(f.category == "quantity_exceeds_grn" for f in res.findings)


def test_3_partial_delivery_and_partial_invoicing() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "Copper Washer", "quantity": "10", "unit_price": "100.00", "gst_rate": "18.00"}],
        grn_items=[{"description": "Copper Washer", "accepted_quantity": "6"}],
        inv_items=[{"description": "Copper Washer", "quantity": "6", "unit_price": "100.00", "gst_rate": "18.00"}],
        po_total="1180.00", inv_sub="600.00", inv_tax="108.00", inv_total="708.00",
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "PARTIALLY_MATCHED"
    assert any(f.category == "partial_delivery" for f in res.findings)


def test_4_price_mismatch_and_tolerance() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "Ball Bearing 6205", "quantity": "10", "unit_price": "100.00", "gst_rate": "18.00"}],
        grn_items=[{"description": "Ball Bearing 6205", "accepted_quantity": "10"}],
        inv_items=[{"description": "Ball Bearing 6205", "quantity": "10", "unit_price": "120.00", "gst_rate": "18.00"}],
        po_total="1180.00", inv_sub="1200.00", inv_tax="216.00", inv_total="1416.00",
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "MISMATCHED"
    assert any(f.category == "price_mismatch" for f in res.findings)


def test_5_gst_mismatch() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "Safety Gloves", "quantity": "10", "unit_price": "100.00", "gst_rate": "12.00"}],
        grn_items=[{"description": "Safety Gloves", "accepted_quantity": "10"}],
        inv_items=[{"description": "Safety Gloves", "quantity": "10", "unit_price": "100.00", "gst_rate": "18.00"}],
        po_total="1120.00", inv_sub="1000.00", inv_tax="180.00", inv_total="1180.00",
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    assert res.outcome == "MISMATCHED"
    assert any(f.category == "gst_rate_mismatch" for f in res.findings)


def test_6_and_7_missing_product_in_grn_and_missing_invoice_item() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[
            {"description": "Item Alpha", "quantity": "5", "unit_price": "100.00"},
            {"description": "Item Beta", "quantity": "5", "unit_price": "100.00"},
        ],
        grn_items=[{"description": "Item Alpha", "accepted_quantity": "5"}],
        inv_items=[{"description": "Item Beta", "quantity": "5", "unit_price": "100.00"}],
        po_total="1000.00", inv_sub="500.00", inv_tax="0.00", inv_total="500.00",
    )
    res = reconcile_three_way(po, grn, inv, use_sie=False)
    cats = {f.category for f in res.findings}
    assert "missing_in_grn" in cats
    assert "missing_invoice_item" in cats


def test_8_and_10_semantic_equivalent_and_uncertain_sie_match() -> None:
    class SemanticMockSIE(MockSIEClient):
        def embed(self, texts: list[str]) -> list[list[float]]:
            # Query + 1 candidate -> high cosine similarity
            return [[1.0, 0.0, 0.0], [0.99, 0.1, 0.0]]

        def rerank(self, query: str, candidates: list[str], top_k: int = 5):
            score = 0.85 if "shaft" in query.lower() else 0.50
            return [{"index": 0, "text": candidates[0], "score": score}]

    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "Mild Steel Cylindrical Rod 20mm", "quantity": "5", "unit_price": "200.00"}],
        grn_items=[{"description": "MS Rod 20mm", "accepted_quantity": "5"}],
        inv_items=[{"description": "CNC Machined Steel Shaft 20mm", "quantity": "5", "unit_price": "200.00"}],
        po_total="1000.00", inv_sub="1000.00", inv_tax="0.00", inv_total="1000.00",
    )
    res_high = reconcile_three_way(po, grn, inv, sie_client=SemanticMockSIE(), use_sie=True)
    assert res_high.outcome == "MATCHED"
    assert res_high.line_item_matches[0]["match_method"] == "sie_semantic"

    # Uncertain semantic match (score = 0.50) -> NEEDS_REVIEW
    po2, grn2, inv2 = _make_doc_pair(
        po_items=[{"description": "Industrial Polymer Sheet", "quantity": "5", "unit_price": "200.00"}],
        grn_items=[{"description": "Industrial Polymer Sheet", "accepted_quantity": "5"}],
        inv_items=[{"description": "Plastic Packaging Roll", "quantity": "5", "unit_price": "200.00"}],
        po_total="1000.00", inv_sub="1000.00", inv_tax="0.00", inv_total="1000.00",
    )
    res_uncertain = reconcile_three_way(po2, grn2, inv2, sie_client=SemanticMockSIE(), use_sie=True)
    assert res_uncertain.outcome == "NEEDS_REVIEW"
    assert any(f.category == "uncertain_semantic_match" for f in res_uncertain.findings)


def test_9_and_11_duplicate_invoice_and_missing_document() -> None:
    po, grn, inv = _make_doc_pair(
        po_items=[{"description": "Bolt", "quantity": "1", "unit_price": "100.00"}],
        grn_items=[{"description": "Bolt", "accepted_quantity": "1"}],
        inv_items=[{"description": "Bolt", "quantity": "1", "unit_price": "100.00"}],
        po_total="100.00", inv_sub="100.00", inv_tax="0.00", inv_total="100.00",
    )
    dup_res = reconcile_three_way(po, grn, inv, duplicate_invoice_count=1, use_sie=False)
    assert dup_res.outcome == "MISMATCHED"
    assert any(f.category == "duplicate_invoice" for f in dup_res.findings)

    missing_res = reconcile_three_way(None, None, inv, use_sie=False)
    assert missing_res.outcome == "INSUFFICIENT_DOCUMENTS"


def test_12_multiple_line_items_out_of_order_and_api_review_flow(
    client: TestClient, db_session: Session, test_org_and_admin
) -> None:
    org, _ = test_org_and_admin

    def _create_extracted_doc(category: str, filename: str, payload: dict) -> Document:
        doc = Document(
            organization_id=org.id,
            category=category,
            original_filename=filename,
            stored_filename=f"{uuid.uuid4().hex}.pdf",
            content_type="application/pdf",
            detected_mime_type="application/pdf",
            file_size_bytes=512,
            storage_path=f"/tmp/{filename}",
            sha256_checksum="a" * 64,
            extraction_status="completed",
        )
        db_session.add(doc)
        db_session.flush()
        db_session.add(
            DocumentExtraction(
                document_id=doc.id,
                detected_category=category,
                processing_status="completed",
                extraction_provider="MOCK_SIE",
                processing_duration_ms=15,
                extracted_data=payload,
                uncertain_fields=[],
                validation_errors=[],
            )
        )
        return doc

    po_data, grn_data, inv_data = _make_doc_pair(
        po_items=[
            {"description": "Item One", "quantity": "2", "unit_price": "500.00", "gst_rate": "18.00"},
            {"description": "Item Two", "quantity": "4", "unit_price": "250.00", "gst_rate": "18.00"},
        ],
        grn_items=[
            {"description": "Item Two", "accepted_quantity": "4"},
            {"description": "Item One", "accepted_quantity": "2"},
        ],
        inv_items=[
            {"description": "Item Two", "quantity": "4", "unit_price": "250.00", "gst_rate": "18.00"},
            {"description": "Item One", "quantity": "2", "unit_price": "500.00", "gst_rate": "18.00"},
        ],
        po_total="2360.00", inv_sub="2000.00", inv_tax="360.00", inv_total="2360.00",
    )

    po_doc = _create_extracted_doc("PURCHASE_ORDER", "po_multi.pdf", po_data)
    grn_doc = _create_extracted_doc("GOODS_RECEIPT_NOTE", "grn_multi.pdf", grn_data)
    inv_doc = _create_extracted_doc("SUPPLIER_INVOICE", "inv_multi.pdf", inv_data)
    db_session.commit()

    run_res = client.post(
        "/api/v1/reconciliation/run",
        json={
            "po_document_id": str(po_doc.id),
            "grn_document_id": str(grn_doc.id),
            "invoice_document_id": str(inv_doc.id),
            "use_sie": True,
        },
    )
    assert run_res.status_code == 200
    rec = run_res.json()["reconciliations"][0]
    assert rec["outcome"] == "MATCHED"
    assert len(rec["line_item_matches"]) == 2

    rec_id = rec["id"]
    assert client.get(f"/api/v1/reconciliation/{rec_id}").status_code == 200
    assert client.get(f"/api/v1/reconciliation/{rec_id}/discrepancies").json() == []

    rev = client.post(
        f"/api/v1/reconciliation/{rec_id}/review",
        json={"reviewer_name": "anita.sharma", "decision": "approved", "notes": "Verified 3-way match"},
    )
    assert rev.status_code == 200
    assert rev.json()["review_decision"] == "approved"

    logs = client.get("/api/v1/audit-logs").json()
    assert any(l["action"] == "RECONCILIATION_REVIEW_APPROVED" for l in logs)
