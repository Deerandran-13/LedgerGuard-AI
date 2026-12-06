from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db.models import (
    Approval,
    AuditLog,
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


def test_csv_formula_injection_neutralization_and_date_validation(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    org, admin = test_org_and_admin

    doc = Document(
        organization_id=org.id,
        uploaded_by_id=admin.id,
        category="INVOICE",
        original_filename="formula_test.pdf",
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=512,
        storage_path="/tmp/formula_test.pdf",
        sha256_checksum="f" * 64,
        extraction_status="completed",
    )
    db_session.add(doc)
    db_session.flush()
    db_session.add(
        DocumentExtraction(
            document_id=doc.id,
            detected_category="INVOICE",
            processing_status="completed",
            extraction_provider="TEST",
            extracted_data={
                "document_type": "INVOICE",
                "supplier": {"name": "=cmd|'/C calc'!A0", "gstin": "27AABCP1234F1Z5"},
                "invoice": {"invoice_number": "+INV-999"},
                "totals": {"grand_total": "1000.00"},
            },
        )
    )
    rec = Reconciliation(
        organization_id=org.id,
        invoice_document_id=doc.id,
        status="flagged",
        outcome="MISMATCHED",
        risk_level="high",
        risk_score=Decimal("30.00"),
        po_total_amount=Decimal("900.00"),
        invoice_total_amount=Decimal("1000.00"),
        discrepancy_amount=Decimal("100.00"),
    )
    db_session.add(rec)
    db_session.flush()
    db_session.add(
        Discrepancy(
            reconciliation_id=rec.id,
            category="price_mismatch",
            severity="high",
            expected_value="900.00",
            actual_value="1000.00",
            variance_amount=Decimal("100.00"),
            explanation="@SUM(1+1) malicious explanation",
        )
    )
    db_session.commit()

    csv_resp = anon_client.get(
        "/api/v1/intelligence/reports/export?report_type=discrepancy_report",
        headers=_hdr(admin),
    )
    assert csv_resp.status_code == 200
    assert "'=cmd|'/C calc'!A0" in csv_resp.text
    assert "'+INV-999" in csv_resp.text
    assert "'@SUM(1+1) malicious explanation" in csv_resp.text

    # Invalid date range rejected cleanly
    bad_range = anon_client.get(
        "/api/v1/intelligence/exposure?start_date=2026-12-31&end_date=2026-01-01",
        headers=_hdr(admin),
    )
    assert bad_range.status_code == 400
    assert bad_range.json()["code"] == "INVALID_DATE_RANGE"


def test_day9_rejected_finding_semantics_and_e2e_demo_scenarios(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    _, other_admin = test_org_and_admin
    seed_demo_data(db_session)

    manager = db_session.scalar(select(User).where(User.email == "demo-manager@msme.in"))
    accountant = db_session.scalar(select(User).where(User.email == "demo-accountant@msme.in"))
    assert manager is not None and accountant is not None

    # Verify seeded scenarios include matched, mismatched, and partially matched outcomes
    recs = anon_client.get("/api/v1/reconciliation", headers=_hdr(manager)).json()
    outcomes = {r["outcome"] for r in recs}
    assert {"MATCHED", "MISMATCHED", "PARTIALLY_MATCHED"}.issubset(outcomes)

    # Reject a pending approval as FINANCE_MANAGER and verify exposure moves to rejected_finding_amount
    queue = anon_client.get("/api/v1/approvals/pending", headers=_hdr(manager)).json()
    target = next(q for q in queue if Decimal(q["discrepancy_amount"]) > Decimal("0"))
    target_var = Decimal(target["discrepancy_amount"])

    before_exp = anon_client.get("/api/v1/intelligence/exposure", headers=_hdr(manager)).json()
    before_rejected = Decimal(before_exp["rejected_finding_amount"])

    # ACCOUNTANT cannot reject
    deny = anon_client.post(
        f"/api/v1/approvals/{target['id']}/decision",
        json={"decision": "rejected", "notes": "Unauthorized"},
        headers=_hdr(accountant),
    )
    assert deny.status_code == 403

    # FINANCE_MANAGER rejects
    ok = anon_client.post(
        f"/api/v1/approvals/{target['id']}/decision",
        json={"decision": "rejected", "notes": "Discrepancy confirmed invalid; rejected."},
        headers=_hdr(manager),
    )
    assert ok.status_code == 200
    assert ok.json()["decision"] == "rejected"

    after_exp = anon_client.get("/api/v1/intelligence/exposure", headers=_hdr(manager)).json()
    assert Decimal(after_exp["rejected_finding_amount"]) >= before_rejected
    assert Decimal(after_exp["human_confirmed_discrepancy"]) == Decimal("0.00")

    # Audit log recorded for rejection
    logs = anon_client.get("/api/v1/audit-logs", headers=_hdr(manager)).json()
    assert any(l["entity_id"] == target["id"] for l in logs)

    # Cross-org isolation for another organization
    assert anon_client.get("/api/v1/intelligence/duplicates", headers=_hdr(other_admin)).json() == []
    assert anon_client.get("/api/v1/intelligence/priorities", headers=_hdr(other_admin)).json() == []
    assert Decimal(anon_client.get("/api/v1/intelligence/exposure", headers=_hdr(other_admin)).json()["total_supported_exposure"]) == Decimal("0.00")
