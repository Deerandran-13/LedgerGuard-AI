from datetime import datetime, timedelta, timezone
from decimal import Decimal

import fitz
import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Organization, User


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 60), text, fontsize=10)
    return doc.tobytes()


def test_day4_5_complete_rbac_jwt_and_e2e_workflow(
    anon_client: TestClient, db_session: Session
) -> None:
    org_a = Organization(name="MSME Alpha", gstin="27AABCA1111A1Z1")
    org_b = Organization(name="MSME Beta", gstin="29AABCB2222B1Z2")
    db_session.add_all([org_a, org_b])
    db_session.flush()

    roles_data = [
        ("admin@alpha.in", "Alpha Admin", "ADMIN", "AdminPass123!"),
        ("mgr@alpha.in", "Alpha Manager", "FINANCE_MANAGER", "ManagerPass123!"),
        ("acct@alpha.in", "Alpha Accountant", "ACCOUNTANT", "Accountant123!"),
        ("viewer@alpha.in", "Alpha Viewer", "VIEWER", "ViewerPass123!"),
    ]
    for email, name, role, pw in roles_data:
        db_session.add(
            User(
                organization_id=org_a.id,
                email=email,
                full_name=name,
                password_hash=hash_password(pw),
                role=role,
                is_active=True,
            )
        )
    db_session.add(
        User(
            organization_id=org_b.id,
            email="mgr@beta.in",
            full_name="Beta Manager",
            password_hash=hash_password("BetaPass123!"),
            role="FINANCE_MANAGER",
            is_active=True,
        )
    )
    db_session.commit()

    # 1. Login with each seeded role & verify no password_hash leaks
    tokens: dict[str, str] = {}
    for email, _, role, pw in roles_data:
        res = anon_client.post("/api/v1/auth/login", json={"email": email, "password": pw})
        assert res.status_code == 200
        body = res.json()
        assert "password_hash" not in body["user"]
        tokens[role] = body["access_token"]
    tokens["BETA_MGR"] = anon_client.post(
        "/api/v1/auth/login", json={"email": "mgr@beta.in", "password": "BetaPass123!"}
    ).json()["access_token"]

    # 2. Invalid password, invalid JWT, expired JWT
    assert (
        anon_client.post(
            "/api/v1/auth/login", json={"email": "admin@alpha.in", "password": "Wrong!"}
        ).status_code
        == 401
    )
    assert (
        anon_client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}
        ).status_code
        == 401
    )
    settings = get_settings()
    expired_tok = jwt.encode(
        {
            "sub": "00000000-0000-0000-0000-000000000001",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        anon_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}
        ).status_code
        == 401
    )

    # 3. ADMIN-only user management
    assert (
        anon_client.get(
            "/api/v1/auth/users", headers={"Authorization": f"Bearer {tokens['ADMIN']}"}
        ).status_code
        == 200
    )
    for non_admin in ("FINANCE_MANAGER", "ACCOUNTANT", "VIEWER"):
        assert (
            anon_client.get(
                "/api/v1/auth/users", headers={"Authorization": f"Bearer {tokens[non_admin]}"}
            ).status_code
            == 403
        )

    # 4. End-to-End Workflow: Upload PO, GRN, Invoice -> Extract -> Reconcile (Gemini disabled vs enabled) -> Review -> Audit
    po_pdf = _pdf_bytes(
        "PURCHASE ORDER\nSupplier: Bharat Steel\nGSTIN: 27AABCB1234F1Z5\n"
        "PO No: PO-E2E-1\nOrder Date: 2026-11-01\n"
        "Steel Rod 7326 10 Nos 100.00 18% 1180.00\nGrand Total: 1180.00\n"
    )
    grn_pdf = _pdf_bytes(
        "GOODS RECEIPT NOTE\nSupplier: Bharat Steel\nGSTIN: 27AABCB1234F1Z5\n"
        "GRN No: GRN-E2E-1\nPO No: PO-E2E-1\nReceipt Date: 2026-11-05\n"
    )
    inv_pdf = _pdf_bytes(
        "TAX INVOICE\nSupplier: Bharat Steel\nGSTIN: 27AABCB1234F1Z5\n"
        "Invoice No: INV-E2E-1\nInvoice Date: 2026-11-06\nPO No: PO-E2E-1\n"
        "Steel Rod 7326 10 Nos 100.00 18% 1180.00\n"
        "Subtotal: 1000.00\nCGST: 90.00\nSGST: 90.00\nGrand Total: 1180.00\n"
    )

    acct_hdr = {"Authorization": f"Bearer {tokens['ACCOUNTANT']}"}
    mgr_hdr = {"Authorization": f"Bearer {tokens['FINANCE_MANAGER']}"}
    viewer_hdr = {"Authorization": f"Bearer {tokens['VIEWER']}"}
    beta_hdr = {"Authorization": f"Bearer {tokens['BETA_MGR']}"}

    # VIEWER cannot upload
    assert (
        anon_client.post(
            "/api/v1/documents/upload",
            headers=viewer_hdr,
            data={"category": "PURCHASE_ORDER"},
            files={"file": ("po.pdf", po_pdf, "application/pdf")},
        ).status_code
        == 403
    )

    po_id = anon_client.post(
        "/api/v1/documents/upload",
        headers=acct_hdr,
        data={"category": "PURCHASE_ORDER"},
        files={"file": ("po.pdf", po_pdf, "application/pdf")},
    ).json()["id"]
    grn_id = anon_client.post(
        "/api/v1/documents/upload",
        headers=acct_hdr,
        data={"category": "GOODS_RECEIPT_NOTE"},
        files={"file": ("grn.pdf", grn_pdf, "application/pdf")},
    ).json()["id"]
    inv_id = anon_client.post(
        "/api/v1/documents/upload",
        headers=acct_hdr,
        data={"category": "SUPPLIER_INVOICE"},
        files={"file": ("inv.pdf", inv_pdf, "application/pdf")},
    ).json()["id"]

    for doc_id in (po_id, grn_id, inv_id):
        proc = anon_client.post(f"/api/v1/documents/{doc_id}/process", headers=acct_hdr)
        assert proc.status_code == 200

    # Run with Gemini disabled -> deterministic fallback
    orig_gem_key = settings.GEMINI_API_KEY
    settings.GEMINI_API_KEY = ""
    try:
        run_fallback = anon_client.post(
            "/api/v1/reconciliation/run",
            headers=acct_hdr,
            json={
                "po_document_id": po_id,
                "grn_document_id": grn_id,
                "invoice_document_id": inv_id,
                "use_sie": False,
            },
        )
        assert run_fallback.status_code == 200
        rec_fb = run_fallback.json()["reconciliations"][0]
        assert rec_fb["outcome"] == "MATCHED"
        assert rec_fb["risk_explanation"]["provider"] == "DETERMINISTIC_FALLBACK"
    finally:
        settings.GEMINI_API_KEY = orig_gem_key

    # Run again with Gemini enabled (if configured) -> deterministic outcome/amounts stay identical
    run_live = anon_client.post(
        "/api/v1/reconciliation/run",
        headers=acct_hdr,
        json={
            "po_document_id": po_id,
            "grn_document_id": grn_id,
            "invoice_document_id": inv_id,
            "use_sie": False,
        },
    )
    assert run_live.status_code == 200
    rec_live = run_live.json()["reconciliations"][0]
    assert rec_live["outcome"] == rec_fb["outcome"]
    assert Decimal(rec_live["invoice_total_amount"]) == Decimal(rec_fb["invoice_total_amount"])
    assert Decimal(rec_live["discrepancy_amount"]) == Decimal(rec_fb["discrepancy_amount"])
    rec_id = rec_live["id"]

    # Cross-org access blocked (403)
    assert anon_client.get(f"/api/v1/documents/{po_id}", headers=beta_hdr).status_code == 403
    assert anon_client.get(f"/api/v1/reconciliation/{rec_id}", headers=beta_hdr).status_code == 403

    # VIEWER and ACCOUNTANT cannot approve (403)
    assert (
        anon_client.post(
            f"/api/v1/reconciliation/{rec_id}/review",
            headers=viewer_hdr,
            json={"decision": "approved"},
        ).status_code
        == 403
    )
    assert (
        anon_client.post(
            f"/api/v1/reconciliation/{rec_id}/review",
            headers=acct_hdr,
            json={"decision": "approved"},
        ).status_code
        == 403
    )

    # FINANCE_MANAGER approves -> 200; duplicate review -> 409
    rev_ok = anon_client.post(
        f"/api/v1/reconciliation/{rec_id}/review",
        headers=mgr_hdr,
        json={"decision": "approved", "notes": "E2E verified"},
    )
    assert rev_ok.status_code == 200
    assert rev_ok.json()["reviewed_by"] == "mgr@alpha.in"

    assert (
        anon_client.post(
            f"/api/v1/reconciliation/{rec_id}/review",
            headers=mgr_hdr,
            json={"decision": "rejected"},
        ).status_code
        == 409
    )

    # Audit log recorded all steps
    logs = anon_client.get("/api/v1/audit-logs", headers=viewer_hdr).json()
    actions = {l["action"] for l in logs}
    assert "DOCUMENT_UPLOADED" in actions
    assert "THREE_WAY_RECONCILIATION_RUN" in actions
    assert "RECONCILIATION_REVIEW_APPROVED" in actions
