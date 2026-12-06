from datetime import date, timedelta
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db.models import (
    Approval,
    Discrepancy,
    Document,
    DocumentExtraction,
    Organization,
    Reconciliation,
    User,
)
from scripts.seed_demo import seed_demo_data


def _hdr(user: User) -> dict[str, str]:
    tok = create_access_token(
        user_id=user.id, organization_id=user.organization_id, role=user.role
    )
    return {"Authorization": f"Bearer {tok}"}


def _add_invoice_doc(
    db: Session,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    checksum: str,
    gstin: str,
    inv_no: str,
    po_no: str,
    inv_date: str,
    total: str,
    desc: str = "CNC Machined Steel Shaft",
) -> Document:
    doc = Document(
        organization_id=org_id,
        uploaded_by_id=user_id,
        category="INVOICE",
        original_filename=filename,
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=1200,
        storage_path=f"/tmp/{filename}",
        sha256_checksum=checksum,
        extraction_status="completed",
    )
    db.add(doc)
    db.flush()
    db.add(
        DocumentExtraction(
            document_id=doc.id,
            detected_category="INVOICE",
            processing_status="completed",
            extraction_provider="TEST",
            extracted_data={
                "document_type": "INVOICE",
                "supplier": {"name": "Precision Gears Ltd", "gstin": gstin},
                "invoice": {
                    "invoice_number": inv_no,
                    "purchase_order_number": po_no,
                    "invoice_date": inv_date,
                },
                "items": [
                    {
                        "description": desc,
                        "quantity": "10",
                        "unit_price": "1000.00",
                        "gst_rate": "18",
                        "total": total,
                    }
                ],
                "totals": {"grand_total": total},
            },
        )
    )
    db.flush()
    return doc


def test_duplicate_detection_variants_false_positives_and_isolation(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    org_a, admin_a = test_org_and_admin

    # Org B user for cross-org isolation
    org_b = Organization(name="Org B", gstin="29AABCB9999B1Z5", is_active=True)
    db_session.add(org_b)
    db_session.flush()
    admin_b = User(
        organization_id=org_b.id,
        email="admin_b@msme.in",
        full_name="Admin B",
        password_hash=hash_password("Pass123!"),
        role="ADMIN",
        is_active=True,
    )
    db_session.add(admin_b)
    db_session.flush()

    # 1. Exact duplicate (same checksum + invoice number)
    _add_invoice_doc(db_session, org_a.id, admin_a.id, "inv1.pdf", "chk_exact", "27AABCP1234F1Z5", "INV-0042", "PO-10", "2026-11-01", "11800.00")
    _add_invoice_doc(db_session, org_a.id, admin_a.id, "inv1_copy.pdf", "chk_exact", "27AABCP1234F1Z5", "INV-0042", "PO-10", "2026-11-01", "11800.00")

    # 2. Formatting variant (INV/42 vs INV-0042, different checksum)
    _add_invoice_doc(db_session, org_a.id, admin_a.id, "inv1_fmt.pdf", "chk_fmt", "27AABCP1234F1Z5", "INV/42", "PO-10", "2026-11-01", "11800.00")

    # 3. Legitimate recurring order from same supplier (different invoice no, PO, total) -> NO false positive
    _add_invoice_doc(db_session, org_a.id, admin_a.id, "inv_legit.pdf", "chk_legit", "27AABCP1234F1Z5", "INV-0099", "PO-99", "2026-11-15", "23600.00")

    # 4. Same invoice number in Org B -> must NEVER appear for Org A
    _add_invoice_doc(db_session, org_b.id, admin_b.id, "orgb.pdf", "chk_exact", "27AABCP1234F1Z5", "INV-0042", "PO-10", "2026-11-01", "11800.00")
    db_session.commit()

    resp = anon_client.get("/api/v1/intelligence/duplicates", headers=_hdr(admin_a))
    assert resp.status_code == 200
    dups = resp.json()
    assert len(dups) >= 2
    assert any(d["confidence_category"] == "EXACT_DUPLICATE_SIGNAL" for d in dups)
    assert any("FORMATTING_VARIANT_INVOICE_NUMBER" in d["signals"] for d in dups)
    assert all(d["primary_invoice_number"] != "INV-0099" and d["duplicate_invoice_number"] != "INV-0099" for d in dups)
    assert all(d["requires_human_review"] is True for d in dups)

    # Org B sees 0 duplicates (only 1 doc in Org B)
    resp_b = anon_client.get("/api/v1/intelligence/duplicates", headers=_hdr(admin_b))
    assert resp_b.status_code == 200
    assert resp_b.json() == []


def test_financial_exposure_no_double_counting_and_status_buckets(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    org, admin = test_org_and_admin
    doc = _add_invoice_doc(db_session, org.id, admin.id, "inv_exp.pdf", "chk_exp", "27AABCP1234F1Z5", "INV-EXP-1", "PO-1", "2026-11-05", "11500.00")

    # Pending reconciliation with BOTH price_mismatch (1500) and total_amount_mismatch (1500):
    # Must NOT double-count as 3000!
    rec1 = Reconciliation(
        organization_id=org.id,
        invoice_document_id=doc.id,
        status="flagged",
        outcome="MISMATCHED",
        risk_level="high",
        risk_score=Decimal("40.00"),
        po_total_amount=Decimal("10000.00"),
        invoice_total_amount=Decimal("11500.00"),
        discrepancy_amount=Decimal("1500.00"),
    )
    db_session.add(rec1)
    db_session.flush()
    db_session.add(Discrepancy(reconciliation_id=rec1.id, category="price_mismatch", severity="high", expected_value="1000.00", actual_value="1150.00", variance_amount=Decimal("1500.00"), explanation="Price mismatch"))
    db_session.add(Discrepancy(reconciliation_id=rec1.id, category="total_amount_mismatch", severity="high", expected_value="10000.00", actual_value="11500.00", variance_amount=Decimal("1500.00"), explanation="Total mismatch"))
    db_session.add(Approval(reconciliation_id=rec1.id, decision="pending"))

    # Approved reconciliation with GST variance (500)
    rec2 = Reconciliation(
        organization_id=org.id,
        invoice_document_id=doc.id,
        status="flagged",
        outcome="MISMATCHED",
        risk_level="medium",
        risk_score=Decimal("20.00"),
        po_total_amount=Decimal("10000.00"),
        invoice_total_amount=Decimal("10500.00"),
        discrepancy_amount=Decimal("500.00"),
        review_decision="approved",
    )
    db_session.add(rec2)
    db_session.flush()
    db_session.add(Discrepancy(reconciliation_id=rec2.id, category="gst_rate_mismatch", severity="medium", expected_value="12%", actual_value="18%", variance_amount=Decimal("500.00"), explanation="GST mismatch"))
    db_session.add(Approval(reconciliation_id=rec2.id, decision="approved"))

    # Rejected reconciliation (human-confirmed discrepancy 800)
    rec3 = Reconciliation(
        organization_id=org.id,
        invoice_document_id=doc.id,
        status="flagged",
        outcome="MISMATCHED",
        risk_level="high",
        risk_score=Decimal("30.00"),
        po_total_amount=Decimal("10000.00"),
        invoice_total_amount=Decimal("10800.00"),
        discrepancy_amount=Decimal("800.00"),
        review_decision="rejected",
    )
    db_session.add(rec3)
    db_session.flush()
    db_session.add(Discrepancy(reconciliation_id=rec3.id, category="quantity_exceeds_grn", severity="high", expected_value="10", actual_value="11", variance_amount=Decimal("800.00"), explanation="Qty exceeds GRN"))
    db_session.add(Approval(reconciliation_id=rec3.id, decision="rejected"))
    db_session.commit()

    resp = anon_client.get("/api/v1/intelligence/exposure", headers=_hdr(admin))
    assert resp.status_code == 200
    exp = resp.json()
    assert Decimal(exp["potential_exposure"]) == Decimal("1500.00")
    assert Decimal(exp["approved_correction_amount"]) == Decimal("500.00")
    assert Decimal(exp["rejected_finding_amount"]) == Decimal("800.00")
    assert Decimal(exp["human_confirmed_discrepancy"]) == Decimal("0.00")
    assert Decimal(exp["total_supported_exposure"]) == Decimal("2800.00")
    assert "not money saved" in exp["methodology_note"].lower()


def test_priorities_supplier_trends_and_csv_reports(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    _, other_admin = test_org_and_admin
    seed_demo_data(db_session)
    manager = db_session.scalar(select(User).where(User.email == "demo-manager@msme.in"))
    assert manager is not None

    # Prioritization
    prio_resp = anon_client.get("/api/v1/intelligence/priorities", headers=_hdr(manager))
    assert prio_resp.status_code == 200
    prios = prio_resp.json()
    assert len(prios) == 8
    assert all(p["priority_level"] in {"CRITICAL", "HIGH", "MEDIUM", "LOW"} for p in prios)
    assert all(len(p["reasons"]) >= 1 for p in prios)

    # Supplier behavioral intelligence (monthly trend + repeated categories)
    sup_list = anon_client.get("/api/v1/suppliers/intelligence", headers=_hdr(manager)).json()
    assert len(sup_list) == 5
    detail = anon_client.get(
        f"/api/v1/suppliers/{sup_list[0]['supplier_key']}/analytics",
        headers=_hdr(manager),
    ).json()
    assert len(detail["monthly_trend"]) >= 1

    # All 6 CSV report exports
    for rtype in (
        "reconciliation_summary",
        "discrepancy_report",
        "supplier_analysis",
        "financial_exposure",
        "duplicate_invoices",
        "approval_history",
    ):
        csv_resp = anon_client.get(
            f"/api/v1/intelligence/reports/export?report_type={rtype}",
            headers=_hdr(manager),
        )
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "Generated At" in csv_resp.text

    # Future date filter yields empty data rows & isolated org sees no demo data
    future = (date.today() + timedelta(days=30)).isoformat()
    iso_csv = anon_client.get(
        f"/api/v1/intelligence/reports/export?report_type=reconciliation_summary&start_date={future}",
        headers=_hdr(other_admin),
    )
    assert iso_csv.status_code == 200
    assert "[DEMO]" not in iso_csv.text
