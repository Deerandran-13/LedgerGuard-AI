from decimal import Decimal
from io import BytesIO

import fitz
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app.ai.sie_client import MockSIEClient, ProductionSIEClient, SIEAccessBlockedError
from app.core.config import get_settings
from app.document_processing.schema_validator import (
    is_valid_gstin,
    validate_extraction_payload,
)


def _make_digital_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), text, fontsize=11)
    return doc.tobytes()


def _make_png_invoice(text_lines: list[str]) -> bytes:
    img = Image.new("RGB", (900, 400), color="white")
    draw = ImageDraw.Draw(img)
    y = 30
    for line in text_lines:
        draw.text((30, y), line, fill="black")
        y += 32
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_pdf_upload_digital_extraction_and_db_persistence(
    client: TestClient, db_session: Session
) -> None:
    pdf_bytes = _make_digital_pdf(
        "TAX INVOICE\n"
        "Supplier: Bharat Precision Pvt Ltd\n"
        "GSTIN: 27AABCB1234F1Z5\n"
        "Invoice No: INV-2026-777\n"
        "Invoice Date: 2026-11-20\n"
        "PO Number: PO-2026-101\n"
        "Subtotal: 10000.00\n"
        "CGST: 900.00\n"
        "SGST: 900.00\n"
        "Grand Total: 11800.00\n"
    )
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("synthetic_invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["id"]
    assert upload_res.json()["detected_mime_type"] == "application/pdf"

    proc_res = client.post(f"/api/v1/documents/{doc_id}/process")
    assert proc_res.status_code == 200
    extraction = proc_res.json()
    assert extraction["detected_category"] == "SUPPLIER_INVOICE"
    assert extraction["extraction_provider"] == "MOCK_SIE"
    assert extraction["processing_status"] == "completed"
    assert extraction["extracted_data"]["supplier"]["gstin"] == "27AABCB1234F1Z5"
    assert extraction["extracted_data"]["invoice"]["invoice_number"] == "INV-2026-777"
    assert extraction["extracted_data"]["totals"]["grand_total"] == "11800.00"
    assert extraction["validation_errors"] == []

    # Verify status & extraction endpoints
    status_res = client.get(f"/api/v1/documents/{doc_id}/status")
    assert status_res.status_code == 200
    assert status_res.json()["processing_status"] == "completed"

    get_ext = client.get(f"/api/v1/documents/{doc_id}/extraction")
    assert get_ext.status_code == 200
    assert get_ext.json()["id"] == extraction["id"]


def test_image_upload_and_scanned_document_processing(client: TestClient) -> None:
    png_bytes = _make_png_invoice(
        [
            "TAX INVOICE",
            "Supplier: Kaveri Packaging",
            "GSTIN: 29AADCK5678M1Z2",
            "Invoice No: INV-IMG-101",
            "Grand Total: 5900.00",
        ]
    )
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"category": "UNKNOWN"},
        files={"file": ("scan.png", png_bytes, "image/png")},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["id"]
    assert upload_res.json()["detected_mime_type"] == "image/png"

    proc_res = client.post(f"/api/v1/documents/{doc_id}/process")
    assert proc_res.status_code == 200
    body = proc_res.json()
    assert body["processing_status"] in {"completed", "needs_review"}
    assert body["extracted_data"]["extraction_metadata"]["source_pages"] == [1]


def test_invalid_file_signature_and_size_restrictions(client: TestClient) -> None:
    # Spoofed PDF extension with non-PDF bytes
    bad_sig = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER", "application/pdf")},
    )
    assert bad_sig.status_code == 400
    assert bad_sig.json()["code"] == "MALFORMED_FILE"

    # Unsupported extension
    bad_ext = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("script.sh", b"#!/bin/sh", "text/plain")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["code"] == "UNSUPPORTED_FILE_TYPE"

    # File size restriction
    settings = get_settings()
    original_mb = settings.MAX_UPLOAD_SIZE_MB
    settings.MAX_UPLOAD_SIZE_MB = 1
    try:
        oversized = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 100))
        too_big = client.post(
            "/api/v1/documents/upload",
            data={"category": "SUPPLIER_INVOICE"},
            files={"file": ("huge.pdf", oversized, "application/pdf")},
        )
        assert too_big.status_code == 413
        assert too_big.json()["code"] == "FILE_TOO_LARGE"
    finally:
        settings.MAX_UPLOAD_SIZE_MB = original_mb


def test_gstin_decimal_validation_and_missing_fields() -> None:
    assert is_valid_gstin("27AABCB1234F1Z5") is True
    assert is_valid_gstin("INVALID123") is False

    # Grand total mismatch & missing invoice_number
    payload = {
        "document_type": "SUPPLIER_INVOICE",
        "supplier": {"name": "Test Co", "gstin": "INVALID_GSTIN", "address": None},
        "invoice": {"invoice_number": None, "invoice_date": "2026-11-20", "currency": "INR"},
        "items": [],
        "totals": {
            "subtotal": "1000.00",
            "total_discount": "0.00",
            "total_tax": "180.00",
            "round_off": "0.00",
            "grand_total": "1500.00",
        },
        "extraction_metadata": {"confidence": None, "uncertain_fields": [], "source_pages": [1]},
    }
    validated, uncertain, errors = validate_extraction_payload("SUPPLIER_INVOICE", payload)
    assert validated["invoice"]["invoice_number"] is None
    assert "invoice.invoice_number" in uncertain
    assert "supplier.gstin" in uncertain
    assert any("Invalid GSTIN" in e for e in errors)
    assert any("Grand total mismatch" in e for e in errors)


def test_manual_extraction_correction_preserves_original_and_audit_log(
    client: TestClient,
) -> None:
    # Upload PDF missing GSTIN -> needs_review
    pdf_bytes = _make_digital_pdf("TAX INVOICE\nInvoice No: INV-MISS-1\nGrand Total: 500.00\n")
    up = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("missing_gstin.pdf", pdf_bytes, "application/pdf")},
    )
    doc_id = up.json()["id"]
    proc = client.post(f"/api/v1/documents/{doc_id}/process")
    assert proc.status_code == 200
    assert proc.json()["processing_status"] == "needs_review"

    corrected_payload = proc.json()["extracted_data"]
    corrected_payload["supplier"]["name"] = "Verified MSME Vendor"
    corrected_payload["supplier"]["gstin"] = "27AABCB1234F1Z5"
    corrected_payload["invoice"]["invoice_date"] = "2026-11-22"

    patch_res = client.patch(
        f"/api/v1/documents/{doc_id}/extraction",
        json={"corrected_by": "anita.sharma@msme.in", "extracted_data": corrected_payload},
    )
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["processing_status"] == "corrected"
    assert patched["corrected_by"].startswith("admin_")
    assert patched["original_extracted_data"]["supplier"]["gstin"] is None
    assert patched["extracted_data"]["supplier"]["gstin"] == "27AABCB1234F1Z5"

    logs = client.get("/api/v1/audit-logs").json()
    assert any(log["action"] == "EXTRACTION_CORRECTED" for log in logs)


def test_extraction_failure_and_api_error_responses(client: TestClient) -> None:
    # 404 on unknown document
    missing = client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404

    # Corrupted PDF passes %PDF- header check but fails PyMuPDF parsing
    corrupt_up = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("corrupt.pdf", b"%PDF-1.4\ngarbage-corrupt-body", "application/pdf")},
    )
    assert corrupt_up.status_code == 201
    corrupt_id = corrupt_up.json()["id"]
    proc_err = client.post(f"/api/v1/documents/{corrupt_id}/process")
    assert proc_err.status_code == 400
    assert proc_err.json()["code"] == "MALFORMED_PDF"


def test_sie_mock_and_production_missing_credentials() -> None:
    mock_client = MockSIEClient()
    assert mock_client.is_mock is True
    res = mock_client.extract_structured("Invoice No: INV-1", "SUPPLIER_INVOICE")
    assert res["adapter"] == "MOCK_SIE"
    assert res["invoice"]["invoice_number"] == "INV-1"

    prod_client = ProductionSIEClient(api_key="")
    try:
        prod_client.extract_structured("Invoice No: INV-1", "SUPPLIER_INVOICE")
        assert False, "Expected SIEAccessBlockedError"
    except SIEAccessBlockedError as exc:
        assert exc.status_code == 503


def test_production_sie_response_mapping_and_conflict_detection() -> None:
    class FakeSDKClient:
        def extract(self, model, items, labels=None):
            return {
                "model": model,
                "id": "item-0",
                "entities": [
                    {"text": "Alpha Precision Ltd", "label": "supplier_name", "score": 0.96},
                    {"text": "27AABCB1234F1Z5", "label": "gstin", "score": 0.91},
                    {"text": "INV-SIE-999", "label": "invoice_number", "score": 0.88},
                ],
                "request": {"id": "req-test-123"},
            }

    prod = ProductionSIEClient(api_key="test-key")
    prod._sdk_client = FakeSDKClient()

    # Deterministic parser sees "Supplier: Beta Traders" and "Invoice No: INV-DET-100" -> conflict!
    merged = prod.extract_structured(
        "TAX INVOICE\nSupplier: Beta Traders\nInvoice No: INV-DET-100\nGrand Total: 1000.00\n",
        "SUPPLIER_INVOICE",
    )
    assert merged["adapter"] == "SIE_SERVERLESS"
    assert merged["supplier"]["gstin"] == "27AABCB1234F1Z5"
    meta = merged["extraction_metadata"]
    assert meta["sie_request_id"] == "req-test-123"
    assert len(meta["conflicts"]) == 2

    validated, uncertain, errors = validate_extraction_payload("SUPPLIER_INVOICE", merged)
    assert "supplier.name" in uncertain
    assert "invoice.invoice_number" in uncertain
    assert any("Extraction conflict" in e for e in errors)


def test_production_sie_failure_handling() -> None:
    from sie_sdk import InsufficientCreditsError, SIEConnectionError
    from app.core.exceptions import AppError

    class FailingCreditsSDK:
        def extract(self, *args, **kwargs):
            raise InsufficientCreditsError("out of credits")

    prod = ProductionSIEClient(api_key="test-key")
    prod._sdk_client = FailingCreditsSDK()
    try:
        prod.extract_structured("Invoice No: INV-1", "SUPPLIER_INVOICE")
        assert False, "Expected AppError"
    except AppError as exc:
        assert exc.status_code == 402
        assert exc.code == "SIE_INSUFFICIENT_CREDITS"

    class TimeoutSDK:
        def extract(self, *args, **kwargs):
            raise SIEConnectionError("timeout")

    prod._sdk_client = TimeoutSDK()
    try:
        prod.extract_structured("Invoice No: INV-1", "SUPPLIER_INVOICE")
        assert False, "Expected AppError"
    except AppError as exc:
        assert exc.status_code == 504
        assert exc.code == "SIE_TIMEOUT"


def test_human_correction_cannot_be_overwritten_by_reprocessing(client: TestClient) -> None:
    pdf_bytes = _make_digital_pdf("TAX INVOICE\nInvoice No: INV-LOCK-1\nGrand Total: 500.00\n")
    up = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("locked.pdf", pdf_bytes, "application/pdf")},
    )
    doc_id = up.json()["id"]
    proc = client.post(f"/api/v1/documents/{doc_id}/process")
    assert proc.status_code == 200

    payload = proc.json()["extracted_data"]
    payload["supplier"]["name"] = "Locked Verified Supplier"
    payload["supplier"]["gstin"] = "27AABCB1234F1Z5"
    payload["invoice"]["invoice_date"] = "2026-11-22"
    patch_res = client.patch(
        f"/api/v1/documents/{doc_id}/extraction",
        json={"corrected_by": "anita@msme.in", "extracted_data": payload},
    )
    assert patch_res.status_code == 200

    reprocess = client.post(f"/api/v1/documents/{doc_id}/process?force=true")
    assert reprocess.status_code == 409
    assert reprocess.json()["code"] == "CORRECTION_LOCKED"


def test_pdf_vector_table_multi_row_extraction_and_round_off(client: TestClient) -> None:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (40, 40),
        "TAX INVOICE\nSupplier: MultiRow Corp\nGSTIN: 27AABCB1234F1Z5\n"
        "Invoice No: INV-TBL-555\nInvoice Date: 2026-11-26\n",
        fontsize=10,
    )
    rows = [
        ["Description", "HSN", "Qty", "Unit", "Unit Price", "GST %", "Total"],
        ["Steel Bolt M10", "7318", "10", "Nos", "100.00", "18%", "1180.00"],
        ["Copper Washer", "7415", "20", "Pcs", "50.00", "18%", "1180.00"],
    ]
    y = 140
    widths = [160, 55, 45, 45, 70, 55, 75]
    for row in rows:
        x = 40
        for idx, cell in enumerate(row):
            rect = fitz.Rect(x, y, x + widths[idx], y + 20)
            page.draw_rect(rect, color=(0, 0, 0), width=0.5)
            page.insert_text((x + 4, y + 14), cell, fontsize=8.5)
            x += widths[idx]
        y += 20
    page.insert_text(
        (40, y + 20),
        "Subtotal: 2000.40\nCGST: 180.04\nSGST: 180.04\nRound Off: -0.48\nGrand Total: 2360.00\n",
        fontsize=10,
    )

    up = client.post(
        "/api/v1/documents/upload",
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("multirow.pdf", doc.tobytes(), "application/pdf")},
    )
    assert up.status_code == 201
    proc = client.post(f"/api/v1/documents/{up.json()['id']}/process")
    assert proc.status_code == 200
    body = proc.json()
    assert body["processing_status"] == "completed"
    items = body["extracted_data"]["items"]
    assert len(items) == 2
    assert items[0]["description"] == "Steel Bolt M10"
    assert items[0]["hsn_sac_code"] == "7318"
    assert items[0]["source_page"] == 1
    assert items[0]["row_index"] == 1
    assert body["extracted_data"]["totals"]["round_off"] == "-0.48"
    assert body["extracted_data"]["totals"]["grand_total"] == "2360.00"


def test_inline_cgst_sgst_igst_labels_and_invoice_number_disambiguation() -> None:
    mock = MockSIEClient()

    cgst_text = (
        "TAX INVOICE\n"
        "Supplier: Deccan Fasteners\n"
        "GSTIN: 36AABCD1111E1Z9\n"
        "Invoice No: INV-CGST-004\n"
        "Invoice Date: 2026-11-23\n"
        "Subtotal: 1000.40\n"
        "CGST @ 9%: 90.04\n"
        "SGST @ 9%: 90.04\n"
        "Round Off: -0.48\n"
        "Grand Total: 1180.00\n"
    )
    parsed_cgst = mock.extract_structured(cgst_text, "SUPPLIER_INVOICE")
    assert parsed_cgst["totals"]["cgst"] == "90.04"
    assert parsed_cgst["totals"]["sgst"] == "90.04"
    assert parsed_cgst["totals"]["total_tax"] == "180.08"
    _, uncertain_c, errors_c = validate_extraction_payload("SUPPLIER_INVOICE", parsed_cgst)
    assert errors_c == []
    assert uncertain_c == []

    igst_text = (
        "TAX INVOICE\n"
        "Supplier: Gujarat Polymers Ltd\n"
        "GSTIN: 24AABCG2222H1Z3\n"
        "Invoice No: INV-IGST-005\n"
        "Invoice Date: 2026-11-24\n"
        "Subtotal: 20000.00\n"
        "IGST @ 18%: 3600.00\n"
        "Grand Total: 23600.00\n"
    )
    parsed_igst = mock.extract_structured(igst_text, "SUPPLIER_INVOICE")
    assert parsed_igst["totals"]["igst"] == "3600.00"
    assert parsed_igst["totals"]["total_tax"] == "3600.00"
    _, uncertain_i, errors_i = validate_extraction_payload("SUPPLIER_INVOICE", parsed_igst)
    assert errors_i == []
    assert uncertain_i == []
