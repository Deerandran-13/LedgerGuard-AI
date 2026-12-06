"""Common multi-channel agent orchestrator.

Unifies Text, Voice/Audio, WhatsApp, and Paper Document inputs into one pipeline:
Intake -> Language Detection -> OCR/Transcription -> Normalized Extraction ->
SIE Matching & Deterministic Rules -> Clarification (Never Guess) -> Guard ->
Localized Response -> Audit Log.
"""

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import re
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.guardrails import GuardrailsService
from app.core.exceptions import AppError
from app.db.models import (
    AgentConversation,
    AgentMessage,
    Document,
    PendingClarification,
    Reconciliation,
    User,
)
from app.document_processing.extraction_pipeline import process_document_pipeline
from app.document_processing.file_validator import validate_and_store_upload
from app.schemas.agent_channel import NormalizedBusinessPayload
from app.services.audit_service import record_audit_log
from app.services.language_service import (
    build_localized_status_message,
    detect_language,
    extract_business_fields_from_text,
    get_localized_clarification,
)
from app.services.reconciliation_service import run_document_three_way_reconciliation
from app.services.voice_service import transcribe_audio_bytes, validate_and_store_audio


def _get_or_create_conversation(
    db: Session,
    organization_id: UUID | None,
    user: User | None,
    channel: str,
    preferred_language: str,
    external_contact_id: str | None = None,
    conversation_id: UUID | None = None,
) -> AgentConversation:
    if conversation_id is not None:
        conv = db.scalar(
            select(AgentConversation)
            .options(
                selectinload(AgentConversation.messages),
                selectinload(AgentConversation.clarifications),
            )
            .where(AgentConversation.id == conversation_id)
        )
        if conv is None:
            raise AppError("Conversation not found.", status_code=404, code="NOT_FOUND")
        if organization_id is not None and conv.organization_id != organization_id:
            raise AppError("Access denied to conversation in another organization.", status_code=403, code="FORBIDDEN_CROSS_ORG")
        return conv

    conv = AgentConversation(
        organization_id=organization_id,
        created_by_id=user.id if user else None,
        channel=channel,
        external_contact_id=external_contact_id,
        preferred_language=preferred_language,
        status="open",
        normalized_payload={},
    )
    db.add(conv)
    db.flush()
    return conv


def _create_clarifications_if_needed(
    db: Session,
    conv: AgentConversation,
    payload: NormalizedBusinessPayload,
    language: str,
    extra_fields: list[tuple[str, str]] | None = None,
) -> list[PendingClarification]:
    created: list[PendingClarification] = []
    targets: list[tuple[str, str]] = []
    for f in payload.missing_fields:
        targets.append((f, f"Required financial field '{f}' is missing."))
    for u in payload.uncertain_fields:
        targets.append((u, f"Field '{u}' is ambiguous or uncertain."))
    if extra_fields:
        targets.extend(extra_fields)

    existing_pending = {
        c.field_name for c in (conv.clarifications or []) if c.status == "pending"
    }
    for field_name, reason in targets[:3]:
        if field_name in existing_pending:
            continue
        q_en, q_ta, q_sel = get_localized_clarification(field_name, "ta" if language == "ta" else "en")
        clar = PendingClarification(
            conversation_id=conv.id,
            organization_id=conv.organization_id,
            field_name=field_name,
            reason=reason,
            question_en=q_en,
            question_ta=q_ta,
            question_sent=q_sel,
            status="pending",
        )
        db.add(clar)
        created.append(clar)
    return created


def _record_guarded_outbound(
    db: Session,
    conv: AgentConversation,
    language: str,
    candidate_text: str,
    *,
    approval_granted: bool = False,
    verified_amounts: set[str] | None = None,
) -> AgentMessage:
    guard = GuardrailsService()
    decision = guard.validate_message(
        candidate_text,
        approval_granted=approval_granted,
        verified_amounts=verified_amounts,
        allow_gstin=False,
    )
    conv.last_guard_decision = decision
    final_text = (
        candidate_text
        if decision["safe"]
        else (
            "சரிபார்ப்பு நிலுவையில் உள்ளது. அங்கீகரிக்கப்பட்ட நிதி மேலாளர் மதிப்பாய்வு தேவை."
            if language == "ta"
            else "Verification pending. Authorized Finance Manager review is required before commitment."
        )
    )
    msg = AgentMessage(
        conversation_id=conv.id,
        direction="outbound",
        channel=conv.channel,
        input_format="text",
        language=language,
        raw_text=final_text,
        guard_passed=decision["safe"],
        guard_details=decision,
    )
    db.add(msg)
    return msg


def _try_run_reconciliation(
    db: Session,
    conv: AgentConversation,
    po_doc_id: UUID | None,
    grn_doc_id: UUID | None,
    inv_doc_id: UUID | None,
    user: User | None,
) -> Reconciliation | None:
    if not inv_doc_id or (not po_doc_id and not grn_doc_id):
        return None
    rec = run_document_three_way_reconciliation(
        db=db,
        po_document_id=po_doc_id,
        grn_document_id=grn_doc_id,
        invoice_document_id=inv_doc_id,
        organization_id=conv.organization_id,
        actor_name=user.email if user else "agent_orchestrator",
        actor_id=user.id if user else None,
        use_sie=True,
    )
    conv.linked_reconciliation_id = rec.id
    return rec


def process_text_intake(
    db: Session,
    *,
    text: str,
    organization_id: UUID | None,
    user: User | None,
    channel: str = "web_text",
    preferred_language: str = "auto",
    external_contact_id: str | None = None,
    conversation_id: UUID | None = None,
    po_document_id: UUID | None = None,
    grn_document_id: UUID | None = None,
) -> AgentConversation:
    """Process English or Tamil text intake through the common orchestrator."""
    lang = detect_language(text, preferred_language)
    conv = _get_or_create_conversation(
        db, organization_id, user, channel, lang, external_contact_id, conversation_id
    )
    conv.preferred_language = lang

    inbound = AgentMessage(
        conversation_id=conv.id,
        direction="inbound",
        channel=channel,
        input_format="text",
        language=lang,
        raw_text=text,
    )
    db.add(inbound)

    norm = extract_business_fields_from_text(
        text=text,
        language=lang,
        channel="whatsapp" if channel == "whatsapp" else "web_text",
        source_reference=external_contact_id or (user.email if user else None),
    )
    conv.normalized_payload = norm.model_dump(mode="json")

    extra_clar: list[tuple[str, str]] = []
    rec: Reconciliation | None = None
    if not norm.missing_fields and not norm.uncertain_fields:
        if po_document_id or grn_document_id:
            # Create synthetic invoice document from normalized payload if linked to PO/GRN
            inv_doc = Document(
                organization_id=organization_id,
                uploaded_by_id=user.id if user else None,
                category="SUPPLIER_INVOICE",
                original_filename=f"{channel}_{norm.invoice_number or 'text'}.txt",
                stored_filename=f"{channel}_{inbound.id}.txt",
                content_type="text/plain",
                detected_mime_type="text/plain",
                file_size_bytes=len(text.encode("utf-8")),
                storage_path=f"channel://{channel}/{inbound.id}",
                sha256_checksum=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                extraction_status="completed",
            )
            db.add(inv_doc)
            db.flush()
            from app.db.models import DocumentExtraction

            db.add(
                DocumentExtraction(
                    document_id=inv_doc.id,
                    detected_category="SUPPLIER_INVOICE",
                    processing_status="completed",
                    extraction_provider=f"CHANNEL_{channel.upper()}",
                    extracted_data={
                        "document_type": "SUPPLIER_INVOICE",
                        "supplier": {"name": norm.supplier_name or "Channel Supplier", "gstin": norm.supplier_gstin},
                        "invoice": {
                            "invoice_number": norm.invoice_number,
                            "invoice_date": norm.invoice_date,
                            "purchase_order_number": norm.po_number,
                        },
                        "items": [
                            {
                                "description": i.description,
                                "quantity": str(i.quantity or "0"),
                                "unit": i.unit or "PCS",
                                "unit_price": str(i.unit_price or "0.00"),
                                "gst_rate": str(i.gst_rate or "0.00"),
                                "total": str(i.line_total or norm.grand_total or "0.00"),
                            }
                            for i in norm.items
                        ],
                        "totals": {"grand_total": str(norm.grand_total or "0.00")},
                    },
                )
            )
            db.flush()
            conv.linked_document_id = inv_doc.id
            rec = _try_run_reconciliation(db, conv, po_document_id, grn_document_id, inv_doc.id, user)

    created_clars = _create_clarifications_if_needed(db, conv, norm, lang, extra_clar)

    if created_clars:
        conv.status = "awaiting_clarification"
        reply = created_clars[0].question_sent
        verified = None
    elif rec is not None:
        conv.status = "ready_for_review"
        reply = build_localized_status_message(lang, rec.outcome, Decimal(rec.discrepancy_amount))
        verified = {str(Decimal(rec.discrepancy_amount).quantize(Decimal("0.01"))), str(Decimal(rec.discrepancy_amount))}
    else:
        conv.status = "ready_for_review"
        reply = (
            f"தகவல் பெறப்பட்டது (ரசீது: {norm.invoice_number}, மொத்தம்: INR {norm.grand_total}). "
            "மூன்று-வழி சரிபார்ப்பிற்கு PO/GRN இணைக்கவும்."
            if lang == "ta"
            else f"Extracted invoice {norm.invoice_number} (INR {norm.grand_total}). Link PO and GRN to run three-way verification."
        )
        verified = {str(norm.grand_total)} if norm.grand_total is not None else None

    _record_guarded_outbound(db, conv, lang, reply, verified_amounts=verified)
    record_audit_log(
        db=db,
        actor_id=user.id if user else None,
        actor_name=user.email if user else (external_contact_id or channel),
        organization_id=organization_id,
        action="AGENT_TEXT_INTAKE",
        entity_type="AgentConversation",
        entity_id=str(conv.id),
        details=f"Channel={channel}, lang={lang}, status={conv.status}, clarifications={len(created_clars)}",
    )
    db.commit()
    return _get_or_create_conversation(db, organization_id, user, channel, lang, external_contact_id, conv.id)


async def process_voice_intake(
    db: Session,
    *,
    file: UploadFile,
    organization_id: UUID | None,
    user: User,
    preferred_language: str = "auto",
    transcript_override: str | None = None,
    conversation_id: UUID | None = None,
) -> AgentConversation:
    """Validate audio, transcribe (English/Tamil), extract, and clarify if uncertain."""
    validated = await validate_and_store_audio(file)
    if transcript_override and transcript_override.strip():
        lang = detect_language(transcript_override, preferred_language)
        transcript = transcript_override.strip()
        conf = Decimal("0.9200")
        t_status = "completed"
    else:
        tr = transcribe_audio_bytes(validated.content, validated.mime_type, preferred_language)
        lang = detect_language(tr.transcript, preferred_language if preferred_language != "auto" else tr.language)
        transcript = tr.transcript
        conf = tr.confidence
        t_status = tr.status

    conv = _get_or_create_conversation(
        db, organization_id, user, "voice", lang, None, conversation_id
    )
    conv.preferred_language = lang

    inbound = AgentMessage(
        conversation_id=conv.id,
        direction="inbound",
        channel="voice",
        input_format="voice",
        language=lang,
        transcript=transcript or None,
        transcription_confidence=conf,
        media_filename=validated.original_filename,
        media_mime_type=validated.mime_type,
        media_storage_path=validated.storage_path,
    )
    db.add(inbound)

    norm = extract_business_fields_from_text(
        text=transcript,
        language=lang,
        channel="voice",
        source_reference=validated.original_filename,
    )
    conv.normalized_payload = norm.model_dump(mode="json")

    extra: list[tuple[str, str]] = []
    if t_status == "uncertain" or conf < Decimal("0.55"):
        extra.append(("audio_unclear", "Audio transcription unavailable or confidence below threshold."))

    created_clars = _create_clarifications_if_needed(db, conv, norm, lang, extra)
    if created_clars:
        conv.status = "awaiting_clarification"
        reply = created_clars[0].question_sent
    else:
        conv.status = "ready_for_review"
        reply = (
            f"குரல் பதிவு பிரித்தெடுக்கப்பட்டது (ரசீது: {norm.invoice_number}, மொத்தம்: INR {norm.grand_total})."
            if lang == "ta"
            else f"Voice intake extracted invoice {norm.invoice_number} (INR {norm.grand_total})."
        )

    _record_guarded_outbound(
        db,
        conv,
        lang,
        reply,
        verified_amounts={str(norm.grand_total)} if norm.grand_total is not None else None,
    )
    record_audit_log(
        db=db,
        actor_id=user.id,
        actor_name=user.email,
        organization_id=organization_id,
        action="AGENT_VOICE_INTAKE",
        entity_type="AgentConversation",
        entity_id=str(conv.id),
        details=f"Audio '{validated.original_filename}', lang={lang}, conf={conf}, clarifications={len(created_clars)}",
    )
    db.commit()
    return _get_or_create_conversation(db, organization_id, user, "voice", lang, None, conv.id)


async def process_document_intake(
    db: Session,
    *,
    file: UploadFile,
    category: str,
    organization_id: UUID | None,
    user: User,
    preferred_language: str = "en",
) -> AgentConversation:
    """Route scanned/PDF documents through the existing extraction pipeline & agent log."""
    validated = await validate_and_store_upload(file)
    doc = Document(
        category=category,
        original_filename=validated.original_filename,
        stored_filename=validated.stored_filename,
        content_type=file.content_type or "application/octet-stream",
        detected_mime_type=validated.detected_mime_type,
        file_size_bytes=validated.file_size_bytes,
        storage_path=validated.storage_path,
        sha256_checksum=validated.sha256_checksum,
        extraction_status="uploaded",
        uploaded_by_id=user.id,
        organization_id=organization_id,
    )
    db.add(doc)
    db.flush()
    extraction = None
    extraction_err: str | None = None
    try:
        extraction = process_document_pipeline(db=db, document=doc, force=False)
    except AppError as exc:
        extraction_err = exc.message

    lang = "ta" if preferred_language == "ta" else "en"
    conv = _get_or_create_conversation(db, organization_id, user, "document", lang)
    conv.linked_document_id = doc.id
    conv.normalized_payload = dict(extraction.extracted_data or {}) if extraction else {}

    db.add(
        AgentMessage(
            conversation_id=conv.id,
            direction="inbound",
            channel="document",
            input_format="document",
            language=lang,
            media_filename=validated.original_filename,
            media_mime_type=validated.detected_mime_type,
            media_storage_path=validated.storage_path,
        )
    )

    if extraction is None:
        conv.status = "awaiting_clarification"
        q_en, q_ta, q_sel = get_localized_clarification("document_unreadable", lang)
        db.add(
            PendingClarification(
                conversation_id=conv.id,
                organization_id=organization_id,
                field_name="invoice_number",
                reason=extraction_err or "Document text could not be extracted.",
                question_en=q_en,
                question_ta=q_ta,
                question_sent=q_sel,
                status="pending",
            )
        )
        reply = q_sel
    elif extraction.validation_errors or extraction.uncertain_fields:
        conv.status = "awaiting_clarification"
        q_en, q_ta, q_sel = get_localized_clarification("invoice_number", lang)
        db.add(
            PendingClarification(
                conversation_id=conv.id,
                organization_id=organization_id,
                field_name=(extraction.uncertain_fields or ["document_validation"])[0],
                reason="; ".join(extraction.validation_errors or extraction.uncertain_fields),
                question_en=q_en,
                question_ta=q_ta,
                question_sent=q_sel,
                status="pending",
            )
        )
        reply = q_sel
    else:
        conv.status = "ready_for_review"
        reply = (
            f"ஆவணம் '{validated.original_filename}' பிரித்தெடுக்கப்பட்டது."
            if lang == "ta"
            else f"Document '{validated.original_filename}' extracted and ready for reconciliation."
        )

    _record_guarded_outbound(db, conv, lang, reply)
    record_audit_log(
        db=db,
        actor_id=user.id,
        actor_name=user.email,
        organization_id=organization_id,
        action="AGENT_DOCUMENT_INTAKE",
        entity_type="AgentConversation",
        entity_id=str(conv.id),
        details=(
            f"Document '{validated.original_filename}', "
            f"status={extraction.processing_status if extraction else 'unreadable_clarification'}"
        ),
    )
    db.commit()
    return _get_or_create_conversation(db, organization_id, user, "document", lang, None, conv.id)


def answer_clarification(
    db: Session,
    *,
    clarification_id: UUID,
    answer_text: str,
    organization_id: UUID | None,
    user: User,
    preferred_language: str = "auto",
) -> AgentConversation:
    """Validate user's clarification answer, update payload, and resume without losing state."""
    clar = db.get(PendingClarification, clarification_id)
    if clar is None:
        raise AppError("Clarification not found.", status_code=404, code="NOT_FOUND")
    if organization_id is not None and clar.organization_id != organization_id:
        raise AppError("Access denied to clarification in another organization.", status_code=403, code="FORBIDDEN_CROSS_ORG")
    if clar.status != "pending":
        raise AppError(f"Clarification already '{clar.status}'.", status_code=409, code="ALREADY_ANSWERED")

    conv = _get_or_create_conversation(db, organization_id, user, "web_text", "en", None, clar.conversation_id)
    lang = detect_language(answer_text, preferred_language if preferred_language != "auto" else conv.preferred_language)
    cleaned = answer_text.strip()

    # Validate specific field formats
    validated_val = cleaned
    if clar.field_name == "supplier_gstin":
        m = re.search(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b", cleaned.upper())
        if not m:
            raise AppError("Invalid 15-character GSTIN format.", status_code=400, code="INVALID_CLARIFICATION")
        validated_val = m.group(1)

    clar.status = "answered"
    clar.answer_text = cleaned
    clar.validated_value = validated_val
    clar.answered_by = user.email
    clar.answered_at = datetime.now(timezone.utc)

    payload = dict(conv.normalized_payload or {})
    if clar.field_name in {"invoice_number", "supplier_gstin", "po_number", "grand_total"}:
        payload[clar.field_name] = validated_val
    missing = [f for f in (payload.get("missing_fields") or []) if f != clar.field_name]
    uncertain = [f for f in (payload.get("uncertain_fields") or []) if f != clar.field_name]
    payload["missing_fields"] = missing
    payload["uncertain_fields"] = uncertain
    conv.normalized_payload = payload

    db.add(
        AgentMessage(
            conversation_id=conv.id,
            direction="inbound",
            channel=conv.channel,
            input_format="text",
            language=lang,
            raw_text=cleaned,
        )
    )

    still_pending = any(
        c.status == "pending" and c.id != clar.id for c in (conv.clarifications or [])
    )
    conv.status = "awaiting_clarification" if still_pending else "ready_for_review"
    reply = (
        f"பதில் பதிவு செய்யப்பட்டது ({clar.field_name} = {validated_val})."
        if lang == "ta"
        else f"Clarification recorded ({clar.field_name} = {validated_val}). Ready for verification."
    )
    _record_guarded_outbound(db, conv, lang, reply)
    record_audit_log(
        db=db,
        actor_id=user.id,
        actor_name=user.email,
        organization_id=organization_id,
        action="CLARIFICATION_ANSWERED",
        entity_type="PendingClarification",
        entity_id=str(clar.id),
        details=f"Field '{clar.field_name}' clarified as '{validated_val}'",
    )
    db.commit()
    return _get_or_create_conversation(db, organization_id, user, conv.channel, lang, None, conv.id)
