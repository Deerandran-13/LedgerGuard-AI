from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.sie_client import MockSIEClient, ProductionSIEClient, SIEAccessBlockedError
from app.db.models import (
    GoodsReceipt,
    Invoice,
    PurchaseOrder,
    Supplier,
    User,
)


def test_health_endpoint_and_db_connection(client: TestClient, db_session: Session) -> None:
    result = db_session.execute(text("SELECT 1")).scalar_one()
    assert result == 1

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["sie_mode"] == "mock"


def test_database_model_creation_and_reconciliation_flow(
    client: TestClient, db_session: Session
) -> None:
    user = User(email="reviewer@msme.in", full_name="Anita Sharma", role="finance_reviewer")
    supplier = Supplier(name="Bharat Steel Works", gstin="27AABCU9603R1ZM", is_verified=True)
    db_session.add_all([user, supplier])
    db_session.flush()

    po = PurchaseOrder(
        po_number="PO-2026-001",
        supplier_id=supplier.id,
        order_date=date(2026, 11, 1),
        subtotal_amount=Decimal("10000.00"),
        tax_amount=Decimal("1800.00"),
        total_amount=Decimal("11800.00"),
    )
    db_session.add(po)
    db_session.flush()

    grn = GoodsReceipt(
        grn_number="GRN-2026-001",
        purchase_order_id=po.id,
        supplier_id=supplier.id,
        receipt_date=date(2026, 11, 5),
    )
    invoice = Invoice(
        invoice_number="INV-2026-901",
        supplier_id=supplier.id,
        purchase_order_id=po.id,
        invoice_date=date(2026, 11, 6),
        subtotal_amount=Decimal("10500.00"),
        cgst_amount=Decimal("945.00"),
        sgst_amount=Decimal("945.00"),
        total_amount=Decimal("12390.00"),
    )
    db_session.add_all([grn, invoice])
    db_session.commit()

    run_res = client.post("/api/v1/reconciliation/run", json={})
    assert run_res.status_code == 200
    body = run_res.json()
    assert body["processed_count"] == 1
    assert body["reconciliations"][0]["status"] == "flagged"
    assert Decimal(body["reconciliations"][0]["discrepancy_amount"]) == Decimal("590.00")

    approvals_res = client.get("/api/v1/approvals")
    assert approvals_res.status_code == 200
    approvals = approvals_res.json()
    assert len(approvals) == 1
    assert approvals[0]["decision"] == "pending"

    decision_res = client.post(
        f"/api/v1/approvals/{approvals[0]['id']}/decision",
        json={"decision": "rejected", "notes": "Overbilled by INR 590"},
    )
    assert decision_res.status_code == 200
    assert decision_res.json()["decision"] == "rejected"


def test_file_upload_validation(client: TestClient) -> None:
    bad_ext = client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["code"] == "UNSUPPORTED_FILE_TYPE"

    empty_file = client.post(
        "/api/v1/documents/upload",
        data={"category": "PO"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_file.status_code == 400
    assert empty_file.json()["code"] == "EMPTY_FILE"

    valid_pdf = client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("../../inv_001.pdf", b"%PDF-1.4 sample content", "application/pdf")},
    )
    assert valid_pdf.status_code == 201
    uploaded = valid_pdf.json()
    assert uploaded["original_filename"] == "inv_001.pdf"
    assert uploaded["category"] == "SUPPLIER_INVOICE"
    assert uploaded["extraction_status"] == "uploaded"


def test_api_validation_rejects_invalid_category(client: TestClient) -> None:
    response = client.post(
        "/api/v1/documents/upload",
        data={"category": "NOT_A_VALID_CATEGORY"},
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert response.status_code == 422


def test_sie_mock_and_production_separation() -> None:
    mock_client = MockSIEClient()
    assert mock_client.is_mock is True
    assert mock_client.extract_structured("sample", "INVOICE")["adapter"] == "MOCK_SIE"

    prod_client = ProductionSIEClient(api_key="")
    assert prod_client.is_mock is False
    try:
        prod_client.extract_structured("sample", "INVOICE")
        assert False, "Expected SIEAccessBlockedError"
    except SIEAccessBlockedError as exc:
        assert exc.status_code == 503
