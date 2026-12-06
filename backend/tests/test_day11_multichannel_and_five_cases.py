from decimal import Decimal
import hashlib
import hmac
import io
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.guardrails import GuardrailsService
from app.ai.sie_client import MockSIEClient
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.models import Approval, AuditLog, Document, DocumentExtraction, Organization, User
from app.engines.three_way_matcher import reconcile_three_way
from app.services.whatsapp_service import _is_allowed_media_url


def _hdr(user: User) -> dict[str, str]:
    tok = create_access_token(
        user_id=user.id, organization_id=user.organization_id, role=user.role
    )
    return {"Authorization": f"Bearer {tok}"}


def _seed_po_and_grn(
    db: Session,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    po_no: str,
    gstin: str,
    po_desc: str,
    grn_desc: str,
    qty: str = "10",
    price: str = "1000.00",
    total: str = "11800.00",
) -> tuple[Document, Document]:
    po = Document(
        organization_id=org_id,
        uploaded_by_id=user_id,
        category="PURCHASE_ORDER",
        original_filename=f"{po_no}.pdf",
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=500,
        storage_path=f"/tmp/{po_no}.pdf",
        sha256_checksum=hashlib.sha256(f"po-{po_no}".encode()).hexdigest(),
        extraction_status="completed",
    )
    db.add(po)
    db.flush()
    db.add(
        DocumentExtraction(
            document_id=po.id,
            detected_category="PURCHASE_ORDER",
            processing_status="completed",
            extraction_provider="SYNTHETIC_DEMO",
            extracted_data={
                "document_type": "PURCHASE_ORDER",
                "supplier": {"name": "[DEMO] Kaveri Precision", "gstin": gstin},
                "purchase_order": {"po_number": po_no},
                "items": [
                    {
                        "description": po_desc,
                        "hsn_sac_code": "7326",
                        "quantity": qty,
                        "unit": "PCS",
                        "unit_price": price,
                        "gst_rate": "18.00",
                        "total": total,
                    }
                ],
                "totals": {"grand_total": total},
            },
        )
    )

    grn = Document(
        organization_id=org_id,
        uploaded_by_id=user_id,
        category="GOODS_RECEIPT_NOTE",
        original_filename=f"GRN-{po_no}.pdf",
        stored_filename=f"{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=500,
        storage_path=f"/tmp/grn-{po_no}.pdf",
        sha256_checksum=hashlib.sha256(f"grn-{po_no}".encode()).hexdigest(),
        extraction_status="completed",
    )
    db.add(grn)
    db.flush()
    db.add(
        DocumentExtraction(
            document_id=grn.id,
            detected_category="GOODS_RECEIPT_NOTE",
            processing_status="completed",
            extraction_provider="SYNTHETIC_DEMO",
            extracted_data={
                "document_type": "GOODS_RECEIPT_NOTE",
                "supplier": {"name": "[DEMO] Kaveri Precision", "gstin": gstin},
                "goods_receipt": {"grn_number": f"GRN-{po_no}", "purchase_order_number": po_no},
                "items": [
                    {
                        "description": grn_desc,
                        "hsn_sac_code": "7326",
                        "received_quantity": qty,
                        "accepted_quantity": qty,
                        "unit": "PCS",
                    }
                ],
            },
        )
    )
    db.commit()
    return po, grn


class _ShaftSIE(MockSIEClient):
    provider_name = "SIE_MESSY_TEST"

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        vecs: list[list[float]] = []
        for t in texts:
            tl = t.lower()
            if "steel" in tl or "rod" in tl or "shaft" in tl or "ms" in tl:
                vecs.append([0.92, 0.08, 0.0])
            else:
                vecs.append([0.05, 0.95, 0.0])
        return vecs

    def rerank(self, query: str, documents: list[str], model: str | None = None) -> list[tuple[int, float]]:
        return [(0, 0.88)] if documents else []


def test_case1_english_text_successful_match_and_case5_human_approval(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    org, admin = test_org_and_admin
    mgr = User(
        organization_id=org.id,
        email="mgr_d11@msme.in",
        full_name="Manager D11",
        password_hash=hash_password("Pass123!"),
        role="FINANCE_MANAGER",
        is_active=True,
    )
    db_session.add(mgr)
    db_session.flush()

    po, grn = _seed_po_and_grn(
        db_session,
        org.id,
        admin.id,
        po_no="PO-D11-01",
        gstin="27AABCK1111A1Z5",
        po_desc="Machined Steel Shaft 20mm",
        grn_desc="Machined Steel Shaft 20mm",
    )

    # Case 1: English text intake linked to PO & GRN -> MATCHED
    resp = anon_client.post(
        "/api/v1/agent/intake/text",
        json={
            "text": (
                "Supplier: [DEMO] Kaveri Precision, GSTIN: 27AABCK1111A1Z5, "
                "PO: PO-D11-01, Invoice No: INV-D11-01, Date: 2026-12-01, "
                "Item: Machined Steel Shaft 20mm, Qty: 10 PCS, Unit Price: 1000.00, "
                "GST: 18%, Grand Total: 11800.00"
            ),
            "channel": "web_text",
            "preferred_language": "en",
            "po_document_id": str(po.id),
            "grn_document_id": str(grn.id),
        },
        headers=_hdr(admin),
    )
    assert resp.status_code == 200
    conv = resp.json()
    assert conv["preferred_language"] == "en"
    assert conv["linked_reconciliation_id"] is not None
    assert conv["last_guard_decision"]["safe"] is True

    # Case 5: Authorized FINANCE_MANAGER reviews and approves; audit trail recorded
    rec_id = conv["linked_reconciliation_id"]
    queue = anon_client.get("/api/v1/approvals/pending", headers=_hdr(mgr)).json()
    app_item = next(a for a in queue if a["reconciliation_id"] == rec_id)
    dec = anon_client.post(
        f"/api/v1/approvals/{app_item['id']}/decision",
        json={"decision": "approved", "notes": "Verified PO, GRN, and invoice."},
        headers=_hdr(mgr),
    )
    assert dec.status_code == 200
    assert dec.json()["decision"] == "approved"

    # Guard permits confirmation only when approval_granted=True
    guard = GuardrailsService()
    assert guard.validate_message("Payment approved for INV-D11-01", approval_granted=False)["safe"] is False
    assert guard.validate_message("Payment approved for INV-D11-01", approval_granted=True)["safe"] is True


def test_case2_messy_product_reference_and_tamil_preservation() -> None:
    po_data = {
        "document_type": "PURCHASE_ORDER",
        "supplier": {"name": "[DEMO] Kaveri Precision", "gstin": "27AABCK1111A1Z5"},
        "purchase_order": {"po_number": "PO-MESSY-1"},
        "items": [{"description": "Machined Steel Shaft 20mm", "quantity": "10", "unit_price": "1000.00", "gst_rate": "18"}],
        "totals": {"grand_total": "11800.00"},
    }
    grn_data = {
        "document_type": "GOODS_RECEIPT_NOTE",
        "supplier": {"name": "[DEMO] Kaveri Precision", "gstin": "27AABCK1111A1Z5"},
        "goods_receipt": {"grn_number": "GRN-MESSY-1"},
        "items": [{"description": "Mild Steel Cylindrical Rod 20mm", "accepted_quantity": "10"}],
    }
    inv_data = {
        "document_type": "SUPPLIER_INVOICE",
        "supplier": {"name": "[DEMO] Kaveri Precision", "gstin": "27AABCK1111A1Z5"},
        "invoice": {"invoice_number": "INV-MESSY-1", "purchase_order_number": "PO-MESSY-1"},
        "items": [{"description": "MS Rod 20mm", "quantity": "10", "unit_price": "1000.00", "gst_rate": "18"}],
        "totals": {"subtotal": "10000.00", "total_tax": "1800.00", "grand_total": "11800.00"},
    }
    res = reconcile_three_way(po_data, grn_data, inv_data, sie_client=_ShaftSIE(), use_sie=True)
    assert res.outcome == "MATCHED"
    assert res.sie_provider == "SIE_MESSY_TEST"
    assert res.line_item_matches[0]["po_description"] == "Machined Steel Shaft 20mm"


def test_case3_unclear_tamil_voice_triggers_clarification_and_resumes(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    _, admin = test_org_and_admin
    # Tamil voice input missing GSTIN & invoice number -> asks Tamil clarification, never guesses
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00"
    resp = anon_client.post(
        "/api/v1/agent/intake/voice",
        data={
            "preferred_language": "ta",
            "transcript_override": "பொருள்: எஃகு தண்டு, அளவு: 10 எண், விலை: 1000, மொத்தம்: 11800",
        },
        files={"file": ("tamil_note.wav", io.BytesIO(wav_bytes), "audio/wav")},
        headers=_hdr(admin),
    )
    assert resp.status_code == 200
    conv = resp.json()
    assert conv["preferred_language"] == "ta"
    assert conv["status"] == "awaiting_clarification"
    assert len(conv["clarifications"]) >= 1
    assert conv["normalized_payload"]["grand_total"] == "11800"

    # Answer clarification -> preserves prior fields & logs audit
    inv_clar = next(c for c in conv["clarifications"] if c["field_name"] == "invoice_number")
    ans = anon_client.post(
        f"/api/v1/agent/clarifications/{inv_clar['id']}/answer",
        json={"answer_text": "INV-TA-2026-01", "preferred_language": "ta"},
        headers=_hdr(admin),
    )
    assert ans.status_code == 200
    updated = ans.json()
    assert updated["normalized_payload"]["invoice_number"] == "INV-TA-2026-01"
    assert updated["normalized_payload"]["grand_total"] == "11800"


def test_case4_scanned_rule_violation_whatsapp_security_and_guard_fail_closed(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    _, admin = test_org_and_admin

    # Case 4: Scanned PNG intake routes through OCR & creates conversation
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (200, 80), color="white").save(buf, format="PNG")
    buf.seek(0)
    doc_resp = anon_client.post(
        "/api/v1/agent/intake/document",
        data={"category": "SUPPLIER_INVOICE", "preferred_language": "en"},
        files={"file": ("scan.png", buf, "image/png")},
        headers=_hdr(admin),
    )
    assert doc_resp.status_code == 200
    assert doc_resp.json()["status"] == "awaiting_clarification"

    # WhatsApp webhook signature + SSRF protection
    settings = get_settings()
    orig_verify = settings.WHATSAPP_VERIFY_TOKEN
    orig_secret = settings.WHATSAPP_APP_SECRET
    try:
        settings.WHATSAPP_VERIFY_TOKEN = "verify-token-123"
        settings.WHATSAPP_APP_SECRET = "wa-app-secret-xyz"

        chal = anon_client.get(
            "/api/v1/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=verify-token-123&hub.challenge=998877"
        )
        assert chal.status_code == 200
        assert chal.text == "998877"

        payload = json.dumps({
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{
                            "from": "919876543210",
                            "type": "text",
                            "text": {"body": "Invoice INV-WA-1 PO-1 Qty 5 Price 500 Total 2950"},
                        }]
                    }
                }]
            }]
        }).encode("utf-8")

        # Invalid signature rejected
        assert (
            anon_client.post(
                "/api/v1/whatsapp/webhook",
                content=payload,
                headers={"X-Hub-Signature-256": "sha256=deadbeef"},
            ).status_code
            == 401
        )

        # Valid HMAC accepted
        sig = "sha256=" + hmac.new(
            settings.WHATSAPP_APP_SECRET.encode("utf-8"), payload, hashlib.sha256
        ).hexdigest()
        ok = anon_client.post(
            "/api/v1/whatsapp/webhook",
            content=payload,
            headers={"X-Hub-Signature-256": sig},
        )
        assert ok.status_code == 200
        assert ok.json()["processed_messages"] == 1
    finally:
        settings.WHATSAPP_VERIFY_TOKEN = orig_verify
        settings.WHATSAPP_APP_SECRET = orig_secret

    assert _is_allowed_media_url("https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1") is True
    assert _is_allowed_media_url("http://169.254.169.254/latest/meta-data/") is False

    # Outgoing Guard blocks unverified amounts, GSTINs, and secrets
    guard = GuardrailsService()
    assert guard.validate_message("Total is INR 99999", verified_amounts={"11800.00"})["safe"] is False
    assert guard.validate_message("GSTIN is 27AABCK1111A1Z5", allow_gstin=False)["safe"] is False


def test_unreadable_document_falls_back_to_tamil_clarification(
    anon_client: TestClient,
    test_org_and_admin: tuple[Organization, User],
    monkeypatch,
) -> None:
    from PIL import Image
    from app.core.exceptions import AppError

    _, admin = test_org_and_admin

    def _boom(**kwargs):
        raise AppError("SIE rejected empty scan", status_code=400, code="SIE_REQUEST_ERROR")

    monkeypatch.setattr("app.services.agent_orchestrator.process_document_pipeline", _boom)

    buf = io.BytesIO()
    Image.new("RGB", (200, 80), color="white").save(buf, format="PNG")
    buf.seek(0)
    resp = anon_client.post(
        "/api/v1/agent/intake/document",
        data={"category": "SUPPLIER_INVOICE", "preferred_language": "ta"},
        files={"file": ("blank.png", buf, "image/png")},
        headers=_hdr(admin),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "awaiting_clarification"
    assert body["preferred_language"] == "ta"
    assert len(body["clarifications"]) == 1
    assert "படிக்க முடியவில்லை" in body["clarifications"][0]["question_sent"]


def test_whatsapp_status_and_startup_diagnostics_never_leak_secrets(caplog) -> None:
    from app.main import create_app
    from app.services.whatsapp_service import get_whatsapp_status

    settings = get_settings()
    orig_tok = settings.WHATSAPP_ACCESS_TOKEN
    orig_pid = settings.WHATSAPP_PHONE_NUMBER_ID
    orig_ver = settings.WHATSAPP_VERIFY_TOKEN
    orig_sec = settings.WHATSAPP_APP_SECRET
    try:
        settings.WHATSAPP_ACCESS_TOKEN = "EAAG_SECRET_TOKEN_VALUE"
        settings.WHATSAPP_PHONE_NUMBER_ID = "123456789012345"
        settings.WHATSAPP_VERIFY_TOKEN = "SECRET_VERIFY_VAL"
        settings.WHATSAPP_APP_SECRET = "SECRET_APP_VAL"

        status_ok = get_whatsapp_status()
        assert status_ok.configured is True
        assert status_ok.mode == "production"
        assert status_ok.missing_env_vars == []

        caplog.clear()
        create_app()
        log_text = caplog.text
        assert "EAAG_SECRET_TOKEN_VALUE" not in log_text
        assert "SECRET_VERIFY_VAL" not in log_text
        assert "SECRET_APP_VAL" not in log_text

        settings.WHATSAPP_ACCESS_TOKEN = ""
        status_missing = get_whatsapp_status()
        assert status_missing.configured is False
        assert "WHATSAPP_ACCESS_TOKEN" in status_missing.missing_env_vars
    finally:
        settings.WHATSAPP_ACCESS_TOKEN = orig_tok
        settings.WHATSAPP_PHONE_NUMBER_ID = orig_pid
        settings.WHATSAPP_VERIFY_TOKEN = orig_ver
        settings.WHATSAPP_APP_SECRET = orig_sec
