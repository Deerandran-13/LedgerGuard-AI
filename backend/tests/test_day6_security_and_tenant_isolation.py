from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
import uuid

import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.models import Approval, AuditLog, Document, Organization, Reconciliation, User


def _headers(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role,
    )
    return {"Authorization": f"Bearer {token}"}


def _make_org_and_users(db: Session, suffix: str) -> tuple[Organization, dict[str, User]]:
    org = Organization(name=f"Org {suffix}", gstin=f"27AABC{suffix[:4].upper().ljust(4, 'X')}1234F1Z5", is_active=True)
    db.add(org)
    db.flush()
    users: dict[str, User] = {}
    for role in ("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT", "VIEWER"):
        u = User(
            organization_id=org.id,
            email=f"{role.lower()}_{suffix}_{uuid.uuid4().hex[:4]}@msme.in",
            full_name=f"{role} {suffix}",
            password_hash=hash_password("SecurePass123!"),
            role=role,
            is_active=True,
        )
        db.add(u)
        db.flush()
        users[role] = u
    db.commit()
    return org, users


def test_authentication_failures_and_inactive_user(
    anon_client: TestClient,
    db_session: Session,
) -> None:
    _, users = _make_org_and_users(db_session, "auth")
    admin = users["ADMIN"]

    # Missing bearer token
    assert anon_client.get("/api/v1/documents").status_code == 401

    # Malformed JWT
    assert (
        anon_client.get(
            "/api/v1/documents",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        ).status_code
        == 401
    )

    # Expired JWT
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(admin.id),
            "org_id": str(admin.organization_id),
            "role": admin.role,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        anon_client.get(
            "/api/v1/documents",
            headers={"Authorization": f"Bearer {expired}"},
        ).status_code
        == 401
    )

    # Invalid credentials & no secret leakage
    bad_login = anon_client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401
    assert settings.JWT_SECRET_KEY not in bad_login.text
    assert "password_hash" not in bad_login.text

    # Inactive user blocked at both login and Bearer token check
    admin.is_active = False
    db_session.commit()
    assert (
        anon_client.post(
            "/api/v1/auth/login",
            json={"email": admin.email, "password": "SecurePass123!"},
        ).status_code
        == 401
    )
    assert (
        anon_client.get("/api/v1/documents", headers=_headers(admin)).status_code == 401
    )


def test_rbac_authorization_and_cross_org_isolation(
    anon_client: TestClient,
    db_session: Session,
) -> None:
    org_a, users_a = _make_org_and_users(db_session, "orga")
    org_b, users_b = _make_org_and_users(db_session, "orgb")

    # VIEWER cannot upload or manage users
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    viewer_upload = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("inv.pdf", pdf_bytes, "application/pdf")},
        headers=_headers(users_a["VIEWER"]),
    )
    assert viewer_upload.status_code == 403

    for non_admin in ("FINANCE_MANAGER", "ACCOUNTANT", "VIEWER"):
        deny_user_mgmt = anon_client.post(
            "/api/v1/auth/users",
            json={
                "email": f"new_{non_admin.lower()}@msme.in",
                "full_name": "New User",
                "password": "Password123!",
                "role": "VIEWER",
            },
            headers=_headers(users_a[non_admin]),
        )
        assert deny_user_mgmt.status_code == 403

    # Seed Org B document, reconciliation, approval, and audit log
    doc_b = Document(
        organization_id=org_b.id,
        uploaded_by_id=users_b["ADMIN"].id,
        category="INVOICE",
        original_filename="orgb_inv.pdf",
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=len(pdf_bytes),
        storage_path="/tmp/orgb_inv.pdf",
        sha256_checksum="b" * 64,
        extraction_status="completed",
    )
    db_session.add(doc_b)
    db_session.flush()

    rec_b = Reconciliation(
        organization_id=org_b.id,
        invoice_document_id=doc_b.id,
        status="flagged",
        outcome="MISMATCHED",
        risk_level="high",
        risk_score=Decimal("55.00"),
        po_total_amount=Decimal("10000.00"),
        invoice_total_amount=Decimal("12000.00"),
        discrepancy_amount=Decimal("2000.00"),
        summary="Org B confidential mismatch",
    )
    db_session.add(rec_b)
    db_session.flush()

    app_b = Approval(reconciliation_id=rec_b.id, decision="pending")
    db_session.add(app_b)
    db_session.add(
        AuditLog(
            organization_id=org_b.id,
            actor_id=users_b["ADMIN"].id,
            actor_name=users_b["ADMIN"].email,
            action="ORG_B_SECRET_ACTION",
            entity_type="Reconciliation",
            entity_id=str(rec_b.id),
            details="Confidential Org B audit entry",
        )
    )
    db_session.commit()

    # Org A ADMIN cannot access Org B records
    hdr_a = _headers(users_a["ADMIN"])
    assert anon_client.get(f"/api/v1/documents/{doc_b.id}", headers=hdr_a).status_code == 403
    assert anon_client.get(f"/api/v1/reconciliation/{rec_b.id}", headers=hdr_a).status_code == 403
    assert (
        anon_client.post(
            f"/api/v1/approvals/{app_b.id}/decision",
            json={"decision": "approved", "notes": "Cross-org attack"},
            headers=hdr_a,
        ).status_code
        == 403
    )

    assert anon_client.get("/api/v1/documents", headers=hdr_a).json() == []
    assert anon_client.get("/api/v1/reconciliation", headers=hdr_a).json() == []
    assert anon_client.get("/api/v1/suppliers/intelligence", headers=hdr_a).json() == []
    assert anon_client.get("/api/v1/approvals/queue", headers=hdr_a).json() == []
    assert anon_client.get("/api/v1/analytics/overview", headers=hdr_a).json()["total_reconciliations"] == 0
    assert anon_client.get("/api/v1/dashboard/summary", headers=hdr_a).json()["total_invoices_processed"] == 0
    assert anon_client.get("/api/v1/audit-logs", headers=hdr_a).json() == []


def test_file_security_validations_and_duplicate_upload(
    anon_client: TestClient,
    db_session: Session,
) -> None:
    _, users = _make_org_and_users(db_session, "filesec")
    hdr = _headers(users["ACCOUNTANT"])

    # Invalid extension
    r_ext = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=hdr,
    )
    assert r_ext.status_code == 400

    # Empty upload
    r_empty = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
        headers=hdr,
    )
    assert r_empty.status_code == 400

    # MIME mismatch / malformed PDF signature
    r_bad_pdf = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("fake.pdf", b"not actually a pdf file", "application/pdf")},
        headers=hdr,
    )
    assert r_bad_pdf.status_code == 400

    # Corrupted image signature
    r_bad_img = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("corrupt.png", b"broken-png-bytes", "image/png")},
        headers=hdr,
    )
    assert r_bad_img.status_code == 400

    # Oversized file (> 10MB)
    settings = get_settings()
    too_big = b"%PDF-1.4\n" + (b"0" * (settings.max_upload_size_bytes + 1024))
    r_big = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("huge.pdf", too_big, "application/pdf")},
        headers=hdr,
    )
    assert r_big.status_code == 413

    # Unsafe filename sanitized + duplicate upload preserves distinct stored_filename
    valid_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    up1 = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("../../etc/passwd.pdf", io.BytesIO(valid_pdf), "application/pdf")},
        headers=hdr,
    )
    assert up1.status_code == 201
    d1 = up1.json()
    assert "/" not in d1["original_filename"]
    assert ".." not in d1["original_filename"]

    up2 = anon_client.post(
        "/api/v1/documents/upload",
        data={"category": "INVOICE"},
        files={"file": ("../../etc/passwd.pdf", io.BytesIO(valid_pdf), "application/pdf")},
        headers=hdr,
    )
    assert up2.status_code == 201
    assert up2.json()["stored_filename"] != d1["stored_filename"]
