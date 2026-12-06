"""Idempotent, repeatable synthetic DEMO dataset seeder for LedgerGuard AI.

All records are isolated inside the dedicated DEMO organization
('[DEMO] Sahyadri MSME Manufacturing Ltd') and never overwrite existing user data.
"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.gemini_explainer import _build_deterministic_fallback
from app.core.security import hash_password
from app.db.models import (
    AgentConversation,
    AgentMessage,
    Approval,
    AuditLog,
    Discrepancy,
    Document,
    DocumentExtraction,
    Organization,
    PendingClarification,
    Reconciliation,
    User,
)
from app.db.session import SessionLocal
from app.engines.three_way_matcher import reconcile_three_way

DEMO_ORG_GSTIN = "27AABLD0000D1Z5"


def _upsert_demo_doc(
    db: Session,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    category: str,
    filename: str,
    payload: dict,
    created_at: datetime,
) -> Document:
    checksum = hashlib.sha256(f"DEMO:{org_id}:{filename}".encode("utf-8")).hexdigest()
    existing = db.scalar(
        select(Document).where(
            Document.organization_id == org_id,
            Document.sha256_checksum == checksum,
        )
    )
    if existing is not None:
        return existing

    doc = Document(
        organization_id=org_id,
        uploaded_by_id=user_id,
        category=category,
        original_filename=filename,
        stored_filename=f"demo_{uuid.uuid4().hex}.pdf",
        content_type="application/pdf",
        detected_mime_type="application/pdf",
        file_size_bytes=2048,
        storage_path=f"/demo/{filename}",
        sha256_checksum=checksum,
        extraction_status="completed",
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(doc)
    db.flush()

    db.add(
        DocumentExtraction(
            document_id=doc.id,
            detected_category=category,
            processing_status="completed",
            extraction_provider="DEMO_SEED",
            model_identifier="synthetic-demo-v1",
            processing_duration_ms=42,
            extracted_data=payload,
            original_extracted_data=payload,
            uncertain_fields=[],
            validation_errors=[],
            created_at=created_at,
            updated_at=created_at,
        )
    )
    return doc


def seed_demo_data(db: Session) -> dict[str, int]:
    """Seed isolated DEMO organization, 4 RBAC users, 5 fictional suppliers, and 8 scenarios."""
    org = db.scalar(select(Organization).where(Organization.gstin == DEMO_ORG_GSTIN))
    if org is None:
        org = Organization(
            name="[DEMO] Sahyadri MSME Manufacturing Ltd",
            gstin=DEMO_ORG_GSTIN,
            is_active=True,
        )
        db.add(org)
        db.flush()

    demo_users = [
        ("demo-admin@msme.in", "Admin User", "ADMIN", "AdminPass123!"),
        ("demo-manager@msme.in", "Anita Sharma (Finance Manager)", "FINANCE_MANAGER", "ManagerPass123!"),
        ("demo-accountant@msme.in", "Rohan Verma (Accountant)", "ACCOUNTANT", "Accountant123!"),
        ("demo-viewer@msme.in", "Audit Viewer", "VIEWER", "ViewerPass123!"),
    ]
    user_map: dict[str, User] = {}
    for email, full_name, role, pw in demo_users:
        u = db.scalar(select(User).where(User.email == email))
        if u is None:
            u = User(
                organization_id=org.id,
                email=email,
                full_name=full_name,
                password_hash=hash_password(pw),
                role=role,
                is_active=True,
            )
            db.add(u)
            db.flush()
        user_map[role] = u

    acct = user_map["ACCOUNTANT"]
    mgr = user_map["FINANCE_MANAGER"]
    now = datetime.now(timezone.utc)

    scenarios = [
        {
            "key": "DEMO-1-MATCHED",
            "days_ago": 35,
            "supplier_name": "[DEMO] Narmada Precision Works",
            "gstin": "27AABDN1001A1Z1",
            "po_no": "DEMO-PO-101",
            "grn_no": "DEMO-GRN-101",
            "inv_no": "DEMO-INV-101",
            "po_items": [{"description": "CNC Machined Shaft 20mm", "hsn_sac_code": "7326", "quantity": "10", "unit_price": "2500.00", "gst_rate": "18.00"}],
            "grn_items": [{"description": "CNC Machined Shaft 20mm", "accepted_quantity": "10"}],
            "inv_items": [{"description": "CNC Machined Shaft 20mm", "hsn_sac_code": "7326", "quantity": "10", "unit_price": "2500.00", "gst_rate": "18.00"}],
            "po_total": "29500.00",
            "inv_sub": "25000.00",
            "inv_tax": "4500.00",
            "inv_total": "29500.00",
            "review": ("approved", "Three-way match verified against GRN-101."),
        },
        {
            "key": "DEMO-2-MATCHED-PENDING",
            "days_ago": 10,
            "supplier_name": "[DEMO] Narmada Precision Works",
            "gstin": "27AABDN1001A1Z1",
            "po_no": "DEMO-PO-102",
            "grn_no": "DEMO-GRN-102",
            "inv_no": "DEMO-INV-102",
            "po_items": [{"description": "Flange Coupling M16", "hsn_sac_code": "7307", "quantity": "20", "unit_price": "800.00", "gst_rate": "18.00"}],
            "grn_items": [{"description": "Flange Coupling M16", "accepted_quantity": "20"}],
            "inv_items": [{"description": "Flange Coupling M16", "hsn_sac_code": "7307", "quantity": "20", "unit_price": "800.00", "gst_rate": "18.00"}],
            "po_total": "18880.00",
            "inv_sub": "16000.00",
            "inv_tax": "2880.00",
            "inv_total": "18880.00",
            "review": None,
        },
        {
            "key": "DEMO-3-PRICE-MISMATCH",
            "days_ago": 8,
            "supplier_name": "[DEMO] Cauvery Packaging Co",
            "gstin": "29AABDC2002B1Z2",
            "po_no": "DEMO-PO-201",
            "grn_no": "DEMO-GRN-201",
            "inv_no": "DEMO-INV-201",
            "po_items": [{"description": "Corrugated Master Cartons", "hsn_sac_code": "4819", "quantity": "500", "unit_price": "40.00", "gst_rate": "18.00"}],
            "grn_items": [{"description": "Corrugated Master Cartons", "accepted_quantity": "500"}],
            "inv_items": [{"description": "Corrugated Master Cartons", "hsn_sac_code": "4819", "quantity": "500", "unit_price": "46.00", "gst_rate": "18.00"}],
            "po_total": "23600.00",
            "inv_sub": "23000.00",
            "inv_tax": "4140.00",
            "inv_total": "27140.00",
            "review": None,
        },
        {
            "key": "DEMO-4-PARTIAL-DELIVERY",
            "days_ago": 22,
            "supplier_name": "[DEMO] Cauvery Packaging Co",
            "gstin": "29AABDC2002B1Z2",
            "po_no": "DEMO-PO-202",
            "grn_no": "DEMO-GRN-202",
            "inv_no": "DEMO-INV-202",
            "po_items": [{"description": "Stretch Film Rolls", "hsn_sac_code": "3920", "quantity": "100", "unit_price": "200.00", "gst_rate": "18.00"}],
            "grn_items": [{"description": "Stretch Film Rolls", "accepted_quantity": "70"}],
            "inv_items": [{"description": "Stretch Film Rolls", "hsn_sac_code": "3920", "quantity": "70", "unit_price": "200.00", "gst_rate": "18.00"}],
            "po_total": "23600.00",
            "inv_sub": "14000.00",
            "inv_tax": "2520.00",
            "inv_total": "16520.00",
            "review": None,
        },
        {
            "key": "DEMO-5-QTY-EXCEEDS-GRN",
            "days_ago": 15,
            "supplier_name": "[DEMO] Vindhya Fasteners Ltd",
            "gstin": "24AABDV3003C1Z3",
            "po_no": "DEMO-PO-301",
            "grn_no": "DEMO-GRN-301",
            "inv_no": "DEMO-INV-301",
            "po_items": [{"description": "High-Tensile Hex Bolts M12", "hsn_sac_code": "7318", "quantity": "100", "unit_price": "150.00", "gst_rate": "18.00"}],
            "grn_items": [{"description": "High-Tensile Hex Bolts M12", "accepted_quantity": "80"}],
            "inv_items": [{"description": "High-Tensile Hex Bolts M12", "hsn_sac_code": "7318", "quantity": "100", "unit_price": "150.00", "gst_rate": "18.00"}],
            "po_total": "17700.00",
            "inv_sub": "15000.00",
            "inv_tax": "2700.00",
            "inv_total": "17700.00",
            "review": ("rejected", "Invoice bills 100 units; GRN confirms only 80 accepted."),
        },
        {
            "key": "DEMO-6-GST-MISMATCH",
            "days_ago": 5,
            "supplier_name": "[DEMO] Godavari Polymers",
            "gstin": "36AABDG4004D1Z4",
            "po_no": "DEMO-PO-401",
            "grn_no": "DEMO-GRN-401",
            "inv_no": "DEMO-INV-401",
            "po_items": [{"description": "HDPE Granules Grade A", "hsn_sac_code": "3901", "quantity": "50", "unit_price": "400.00", "gst_rate": "12.00"}],
            "grn_items": [{"description": "HDPE Granules Grade A", "accepted_quantity": "50"}],
            "inv_items": [{"description": "HDPE Granules Grade A", "hsn_sac_code": "3901", "quantity": "50", "unit_price": "400.00", "gst_rate": "18.00"}],
            "po_total": "22400.00",
            "inv_sub": "20000.00",
            "inv_tax": "3600.00",
            "inv_total": "23600.00",
            "review": None,
        },
        {
            "key": "DEMO-7-DUPLICATE-INVOICE",
            "days_ago": 3,
            "supplier_name": "[DEMO] Godavari Polymers",
            "gstin": "36AABDG4004D1Z4",
            "po_no": "DEMO-PO-401",
            "grn_no": "DEMO-GRN-401",
            "inv_no": "DEMO-INV-401",
            "po_items": [{"description": "HDPE Granules Grade A", "hsn_sac_code": "3901", "quantity": "50", "unit_price": "400.00", "gst_rate": "12.00"}],
            "grn_items": [{"description": "HDPE Granules Grade A", "accepted_quantity": "50"}],
            "inv_items": [{"description": "HDPE Granules Grade A", "hsn_sac_code": "3901", "quantity": "50", "unit_price": "400.00", "gst_rate": "18.00"}],
            "po_total": "22400.00",
            "inv_sub": "20000.00",
            "inv_tax": "3600.00",
            "inv_total": "23600.00",
            "dup_count": 1,
            "review": None,
        },
        {
            "key": "DEMO-8-UNCERTAIN-SEMANTIC",
            "days_ago": 1,
            "supplier_name": "[DEMO] Sutlej Industrial Tools",
            "gstin": "07AABDS5005E1Z5",
            "po_no": "DEMO-PO-501",
            "grn_no": "DEMO-GRN-501",
            "inv_no": "DEMO-INV-501",
            "po_items": [{"description": "Carbide Milling Cutter 10mm", "hsn_sac_code": "8207", "quantity": "10", "unit_price": "1200.00", "gst_rate": "18.00"}],
            "grn_items": [{"description": "Carbide Cutter 10mm Tool", "accepted_quantity": "10"}],
            "inv_items": [{"description": "Solid Carbide End Mill 10mm", "hsn_sac_code": "8207", "quantity": "10", "unit_price": "1200.00", "gst_rate": "18.00"}],
            "po_total": "14160.00",
            "inv_sub": "12000.00",
            "inv_tax": "2160.00",
            "inv_total": "14160.00",
            "review": None,
        },
    ]

    created_recs = 0
    for sc in scenarios:
        ts = now - timedelta(days=sc["days_ago"])
        po_payload = {
            "document_type": "PURCHASE_ORDER",
            "supplier": {"name": sc["supplier_name"], "gstin": sc["gstin"]},
            "purchase_order": {"po_number": sc["po_no"], "order_date": ts.date().isoformat()},
            "items": sc["po_items"],
            "totals": {"grand_total": sc["po_total"]},
        }
        grn_payload = {
            "document_type": "GOODS_RECEIPT_NOTE",
            "supplier": {"name": sc["supplier_name"], "gstin": sc["gstin"]},
            "goods_receipt": {"grn_number": sc["grn_no"], "purchase_order_number": sc["po_no"]},
            "items": sc["grn_items"],
        }
        inv_payload = {
            "document_type": "SUPPLIER_INVOICE",
            "supplier": {"name": sc["supplier_name"], "gstin": sc["gstin"]},
            "invoice": {
                "invoice_number": sc["inv_no"],
                "invoice_date": ts.date().isoformat(),
                "purchase_order_number": sc["po_no"],
            },
            "items": sc["inv_items"],
            "totals": {
                "subtotal": sc["inv_sub"],
                "total_discount": "0.00",
                "total_tax": sc["inv_tax"],
                "round_off": "0.00",
                "grand_total": sc["inv_total"],
            },
        }

        po_doc = _upsert_demo_doc(db, org.id, acct.id, "PURCHASE_ORDER", f"{sc['key']}_PO.pdf", po_payload, ts)
        grn_doc = _upsert_demo_doc(db, org.id, acct.id, "GOODS_RECEIPT_NOTE", f"{sc['key']}_GRN.pdf", grn_payload, ts)
        inv_doc = _upsert_demo_doc(db, org.id, acct.id, "SUPPLIER_INVOICE", f"{sc['key']}_INV.pdf", inv_payload, ts)

        existing_rec = db.scalar(
            select(Reconciliation).where(
                Reconciliation.organization_id == org.id,
                Reconciliation.invoice_document_id == inv_doc.id,
            )
        )
        if existing_rec is not None:
            continue

        result = reconcile_three_way(
            po_payload,
            grn_payload,
            inv_payload,
            duplicate_invoice_count=sc.get("dup_count", 0),
            use_sie=False,
        )
        expl = _build_deterministic_fallback(
            outcome=result.outcome,
            line_item_matches=result.line_item_matches,
            findings=[{"category": f.category, "explanation": f.explanation} for f in result.findings],
            error_reason="Seeded DEMO explanation.",
        )

        rec = Reconciliation(
            organization_id=org.id,
            po_document_id=po_doc.id,
            grn_document_id=grn_doc.id,
            invoice_document_id=inv_doc.id,
            status=result.status,
            outcome=result.outcome,
            risk_level=result.risk_level,
            risk_score=result.risk_score,
            po_total_amount=result.po_total_amount,
            invoice_total_amount=result.invoice_total_amount,
            discrepancy_amount=result.discrepancy_amount,
            summary=f"[DEMO] {result.summary}",
            line_item_matches=result.line_item_matches,
            sie_provider="DEMO_SEED",
            processing_duration_ms=result.processing_duration_ms,
            risk_explanation=expl.model_dump(mode="json"),
            created_at=ts,
            updated_at=ts,
        )
        if sc["review"]:
            dec, notes = sc["review"]
            rec.reviewed_by = mgr.email
            rec.review_decision = dec
            rec.review_notes = notes
            rec.reviewed_at = ts
        db.add(rec)
        db.flush()

        for f in result.findings:
            db.add(
                Discrepancy(
                    reconciliation_id=rec.id,
                    category=f.category,
                    severity=f.severity,
                    field_name=f.field_name,
                    expected_value=f.expected_value,
                    actual_value=f.actual_value,
                    variance_amount=f.variance_amount,
                    explanation=f.explanation,
                    source_references={
                        "po_filename": po_doc.original_filename,
                        "grn_filename": grn_doc.original_filename,
                        "invoice_filename": inv_doc.original_filename,
                    },
                    created_at=ts,
                    updated_at=ts,
                )
            )

        app_dec = sc["review"][0] if sc["review"] else "pending"
        app_notes = sc["review"][1] if sc["review"] else None
        db.add(
            Approval(
                reconciliation_id=rec.id,
                reviewer_id=mgr.id if sc["review"] else None,
                decision=app_dec,
                notes=app_notes,
                decided_at=ts if sc["review"] else None,
                created_at=ts,
                updated_at=ts,
            )
        )
        db.add(
            AuditLog(
                organization_id=org.id,
                actor_id=acct.id,
                actor_name=acct.email,
                action="DEMO_RECONCILIATION_SEEDED",
                entity_type="Reconciliation",
                entity_id=str(rec.id),
                details=f"[DEMO] {sc['key']} ({result.outcome})",
                created_at=ts,
                updated_at=ts,
            )
        )
        created_recs += 1

    # Seed idempotent [DEMO] multi-channel Agent conversations if none exist yet
    existing_convs = db.scalar(
        select(AgentConversation).where(AgentConversation.organization_id == org.id)
    )
    if existing_convs is None:
        first_rec = db.scalar(
            select(Reconciliation)
            .where(Reconciliation.organization_id == org.id)
            .order_by(Reconciliation.created_at.desc())
        )
        # 1. English web_text matched conversation
        c_en = AgentConversation(
            organization_id=org.id,
            created_by_id=acct.id,
            channel="web_text",
            preferred_language="en",
            status="ready_for_review",
            linked_reconciliation_id=first_rec.id if first_rec else None,
            normalized_payload={
                "supplier_name": "[DEMO] Bharat Precision Components",
                "supplier_gstin": "27AABDB1001A1Z5",
                "po_number": "DEMO-PO-101",
                "invoice_number": "DEMO-INV-101",
                "grand_total": "141600.00",
                "source_channel": "web_text",
                "original_language": "en",
            },
            last_guard_decision={"safe": True, "adapter": "DETERMINISTIC_POLICY_GUARD"},
        )
        db.add(c_en)
        db.flush()
        db.add(
            AgentMessage(
                conversation_id=c_en.id,
                direction="inbound",
                channel="web_text",
                input_format="text",
                language="en",
                raw_text="[DEMO] Invoice DEMO-INV-101 for PO DEMO-PO-101, GSTIN 27AABDB1001A1Z5, Qty 100 PCS, Total INR 141600.00",
            )
        )
        db.add(
            AgentMessage(
                conversation_id=c_en.id,
                direction="outbound",
                channel="web_text",
                input_format="text",
                language="en",
                raw_text="Three-way verification completed (MATCHED). Pending authorized Finance Manager approval.",
                guard_passed=True,
                guard_details={"safe": True, "adapter": "DETERMINISTIC_POLICY_GUARD"},
            )
        )

        # 2. Tamil voice clarification conversation
        c_ta = AgentConversation(
            organization_id=org.id,
            created_by_id=acct.id,
            channel="voice",
            preferred_language="ta",
            status="awaiting_clarification",
            normalized_payload={
                "supplier_name": "[DEMO] Kaveri Agro & Packaging",
                "items": [{"description": "எஃகு தண்டு 20mm", "quantity": "10", "unit": "PCS"}],
                "grand_total": "11800.00",
                "source_channel": "voice",
                "original_language": "ta",
                "missing_fields": ["supplier_gstin"],
            },
            last_guard_decision={"safe": True, "adapter": "DETERMINISTIC_POLICY_GUARD"},
        )
        db.add(c_ta)
        db.flush()
        db.add(
            AgentMessage(
                conversation_id=c_ta.id,
                direction="inbound",
                channel="voice",
                input_format="voice",
                language="ta",
                transcript="[DEMO] பொருள்: எஃகு தண்டு 20mm, அளவு: 10 எண், மொத்தம்: 11800",
                transcription_confidence=Decimal("0.8800"),
                media_filename="demo_tamil_voice.wav",
                media_mime_type="audio/wav",
            )
        )
        db.add(
            PendingClarification(
                conversation_id=c_ta.id,
                organization_id=org.id,
                field_name="supplier_gstin",
                reason="Required financial field 'supplier_gstin' is missing.",
                question_en="Supplier GSTIN is missing. Please confirm the 15-character GSTIN on the invoice.",
                question_ta="சப்ளையர் GSTIN இல்லை. ரசீதில் உள்ள 15 இலக்க GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                question_sent="சப்ளையர் GSTIN இல்லை. ரசீதில் உள்ள 15 இலக்க GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                status="pending",
            )
        )

    db.commit()
    return {"created_reconciliations": created_recs}


def reset_demo_data(db: Session, *, confirm: bool = False) -> dict[str, int]:
    """Safely delete and re-seed ONLY the isolated DEMO organization.

    Never deletes or modifies any real organization data.
    """
    if not confirm:
        raise ValueError(
            "Explicit confirmation required: pass confirm=True (or --confirm-demo-reset)."
        )
    demo_org = db.scalar(select(Organization).where(Organization.gstin == DEMO_ORG_GSTIN))
    removed_orgs = 0
    if demo_org is not None:
        db.delete(demo_org)
        db.commit()
        removed_orgs = 1
    seeded = seed_demo_data(db)
    return {"removed_demo_orgs": removed_orgs, **seeded}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LedgerGuard AI Demo Data Seeder")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete and re-seed ONLY the isolated [DEMO] organization.",
    )
    parser.add_argument(
        "--confirm-demo-reset",
        action="store_true",
        help="Required explicit confirmation flag when using --reset.",
    )
    args = parser.parse_args()

    with SessionLocal() as session:
        if args.reset:
            result = reset_demo_data(session, confirm=args.confirm_demo_reset)
            print("DEMO reset result:", result)
        else:
            summary = seed_demo_data(session)
            print("DEMO seed result:", summary)
