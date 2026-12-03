from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.gemini_explainer import generate_risk_explanation
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.models import Document, DocumentExtraction, Organization, User


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user_id=user.id, organization_id=user.organization_id, role=user.role)
    return {"Authorization": f"Bearer {token}"}


def _seed_org_user(db: Session, org: Organization, role: str, email: str) -> User:
    u = User(
        organization_id=org.id,
        email=email,
        full_name=f"{role} User",
        password_hash=hash_password("SecurePass123!"),
        role=role,
        is_active=True,
    )
    db.add(u)
    db.flush()
    return u


def _seed_extracted_doc(
    db: Session, org: Organization, category: str, filename: str, payload: dict
) -> Document:
    doc = Document(
        organization_id=org.id,
        category=category,
        original_filename=filename,
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=256,
        storage_path=f"/tmp/{filename}",
        sha256_checksum="b" * 64,
        extraction_status="completed",
    )
    db.add(doc)
    db.flush()
    db.add(
        DocumentExtraction(
            document_id=doc.id,
            detected_category=category,
            processing_status="completed",
            extraction_provider="MOCK_SIE",
            processing_duration_ms=10,
            extracted_data=payload,
            uncertain_fields=[],
            validation_errors=[],
        )
    )
    return doc


def test_auth_registration_login_and_no_password_leak(anon_client: TestClient) -> None:
    reg = anon_client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Kaveri MSME Pvt Ltd",
            "organization_gstin": "29AABCK1111A1Z5",
            "email": "founder@kaveri.in",
            "full_name": "Kaveri Founder",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    body = reg.json()
    assert "access_token" in body
    assert body["user"]["role"] == "ADMIN"
    assert "password_hash" not in body["user"]
    assert "password" not in body["user"]

    login = anon_client.post(
        "/api/v1/auth/login",
        json={"email": "founder@kaveri.in", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "founder@kaveri.in"

    bad_login = anon_client.post(
        "/api/v1/auth/login",
        json={"email": "founder@kaveri.in", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401


def test_unauthorized_forbidden_and_cross_org_isolation(
    anon_client: TestClient, db_session: Session
) -> None:
    # Unauthenticated request rejected (401)
    assert anon_client.get("/api/v1/documents").status_code == 401
    assert anon_client.get("/api/v1/reconciliation").status_code == 401

    org_a = Organization(name="Org Alpha", gstin="27AABCA1111A1Z1")
    org_b = Organization(name="Org Beta", gstin="29AABCB2222B1Z2")
    db_session.add_all([org_a, org_b])
    db_session.flush()

    acct_a = _seed_org_user(db_session, org_a, "ACCOUNTANT", "acct@alpha.in")
    viewer_a = _seed_org_user(db_session, org_a, "VIEWER", "viewer@alpha.in")
    mgr_a = _seed_org_user(db_session, org_a, "FINANCE_MANAGER", "mgr@alpha.in")
    mgr_b = _seed_org_user(db_session, org_b, "FINANCE_MANAGER", "mgr@beta.in")

    po_doc = _seed_extracted_doc(
        db_session,
        org_a,
        "PURCHASE_ORDER",
        "po_a.pdf",
        {
            "document_type": "PURCHASE_ORDER",
            "supplier": {"name": "Vendor", "gstin": "27AABCA1111A1Z1"},
            "purchase_order": {"po_number": "PO-A1"},
            "items": [{"description": "Bolt", "quantity": "10", "unit_price": "100.00"}],
            "totals": {"grand_total": "1000.00"},
        },
    )
    grn_doc = _seed_extracted_doc(
        db_session,
        org_a,
        "GOODS_RECEIPT_NOTE",
        "grn_a.pdf",
        {
            "document_type": "GOODS_RECEIPT_NOTE",
            "goods_receipt": {"grn_number": "GRN-A1"},
            "items": [{"description": "Bolt", "accepted_quantity": "8"}],
        },
    )
    inv_doc = _seed_extracted_doc(
        db_session,
        org_a,
        "SUPPLIER_INVOICE",
        "inv_a.pdf",
        {
            "document_type": "SUPPLIER_INVOICE",
            "supplier": {"name": "Vendor", "gstin": "27AABCA1111A1Z1"},
            "invoice": {"invoice_number": "INV-A1", "purchase_order_number": "PO-A1"},
            "items": [{"description": "Bolt", "quantity": "10", "unit_price": "100.00"}],
            "totals": {"subtotal": "1000.00", "total_tax": "0.00", "grand_total": "1000.00"},
        },
    )
    db_session.commit()

    # VIEWER cannot upload or run reconciliation (403)
    viewer_upload = anon_client.post(
        "/api/v1/documents/upload",
        headers=_auth_header(viewer_a),
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("v.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert viewer_upload.status_code == 403

    # ACCOUNTANT can run reconciliation, and Gemini fallback generates risk_explanation
    run_res = anon_client.post(
        "/api/v1/reconciliation/run",
        headers=_auth_header(acct_a),
        json={
            "po_document_id": str(po_doc.id),
            "grn_document_id": str(grn_doc.id),
            "invoice_document_id": str(inv_doc.id),
            "use_sie": False,
        },
    )
    assert run_res.status_code == 200
    rec = run_res.json()["reconciliations"][0]
    assert rec["outcome"] == "MISMATCHED"
    assert rec["risk_explanation"]["provider"] in {"GEMINI_API", "DETERMINISTIC_FALLBACK"}
    rec_id = rec["id"]

    # ACCOUNTANT cannot approve/reject reconciliation (403 Unauthorized approval)
    acct_review = anon_client.post(
        f"/api/v1/reconciliation/{rec_id}/review",
        headers=_auth_header(acct_a),
        json={"decision": "approved", "notes": "Unauthorized attempt"},
    )
    assert acct_review.status_code == 403

    # Cross-organization access from Org B manager is blocked (403)
    cross_doc = anon_client.get(
        f"/api/v1/documents/{po_doc.id}", headers=_auth_header(mgr_b)
    )
    assert cross_doc.status_code == 403
    cross_rec = anon_client.get(
        f"/api/v1/reconciliation/{rec_id}", headers=_auth_header(mgr_b)
    )
    assert cross_rec.status_code == 403

    # FINANCE_MANAGER of Org A can review once; duplicate review is blocked (409)
    mgr_review = anon_client.post(
        f"/api/v1/reconciliation/{rec_id}/review",
        headers=_auth_header(mgr_a),
        json={"decision": "rejected", "notes": "Qty exceeds GRN"},
    )
    assert mgr_review.status_code == 200
    assert mgr_review.json()["reviewed_by"] == "mgr@alpha.in"

    dup_review = anon_client.post(
        f"/api/v1/reconciliation/{rec_id}/review",
        headers=_auth_header(mgr_a),
        json={"decision": "approved", "notes": "Conflicting re-review"},
    )
    assert dup_review.status_code == 409


def test_gemini_unavailable_fallback_preserves_deterministic_facts() -> None:
    settings = get_settings()
    orig_key = settings.GEMINI_API_KEY
    settings.GEMINI_API_KEY = ""
    try:
        res = generate_risk_explanation(
            outcome="MISMATCHED",
            po_total="1000.00",
            invoice_total="1200.00",
            discrepancy_amount="200.00",
            line_item_matches=[{"invoice_description": "Steel Bolt", "status": "MISMATCHED", "match_method": "exact_description"}],
            findings=[{"category": "quantity_exceeds_grn", "severity": "high", "explanation": "Invoice qty 15 exceeds GRN qty 12."}],
        )
        assert res.status == "fallback"
        assert res.provider == "DETERMINISTIC_FALLBACK"
        assert "MISMATCHED" in res.summary
        assert "Invoice qty 15 exceeds GRN qty 12." in res.discrepancy_explanations
    finally:
        settings.GEMINI_API_KEY = orig_key


def test_decimal_precision_and_transaction_rollback(db_session: Session) -> None:
    org = Organization(name="Rollback Org")
    db_session.add(org)
    db_session.commit()

    # Rollback on mid-transaction failure leaves no partial user row
    try:
        db_session.add(User(organization_id=org.id, email="u1@org.in", full_name="U1", role="VIEWER"))
        db_session.flush()
        raise RuntimeError("Simulated mid-transaction failure")
    except RuntimeError:
        db_session.rollback()

    assert db_session.query(User).filter(User.email == "u1@org.in").count() == 0
    assert Decimal("1000.40") + Decimal("90.04") + Decimal("90.04") - Decimal("0.48") == Decimal("1180.00")
