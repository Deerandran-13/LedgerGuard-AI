import hashlib
import json
import logging
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import get_current_user
from app.db.models import Document, Organization, User
from app.db.session import get_db
from app.document_processing.extraction_pipeline import process_document_pipeline
from app.schemas.agent_channel import WhatsAppStatusOut
from app.services.agent_orchestrator import process_text_intake
from app.services.voice_service import transcribe_audio_bytes
from app.services.whatsapp_service import (
    download_whatsapp_media,
    get_whatsapp_status,
    send_whatsapp_text,
    verify_webhook_signature,
)

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp Cloud API"])
logger = logging.getLogger(__name__)


def _resolve_default_org_id(db: Session) -> uuid.UUID | None:
    """Attach inbound WhatsApp records to the primary active organization when available."""
    org = db.scalar(
        select(Organization)
        .where(Organization.is_active.is_(True))
        .order_by(Organization.created_at.asc())
        .limit(1)
    )
    return org.id if org is not None else None


@router.get("/status", response_model=WhatsAppStatusOut)
def whatsapp_status(current_user: User = Depends(get_current_user)) -> WhatsAppStatusOut:
    """Report WhatsApp Business Cloud API configuration status without exposing secrets."""
    return get_whatsapp_status()


@router.get("/webhook")
def verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> Response:
    """Official Meta WhatsApp webhook verification challenge."""
    settings = get_settings()
    if (
        hub_mode == "subscribe"
        and settings.WHATSAPP_VERIFY_TOKEN
        and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN
        and hub_challenge is not None
    ):
        return Response(content=hub_challenge, media_type="text/plain")
    raise AppError("WhatsApp webhook verification failed.", status_code=403, code="WEBHOOK_VERIFY_FAILED")


@router.post("/webhook")
async def receive_whatsapp_webhook(
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Verify X-Hub-Signature-256 and route inbound WhatsApp messages to the common orchestrator."""
    raw_body = await request.body()
    sig = request.headers.get("X-Hub-Signature-256")
    if not verify_webhook_signature(raw_body, sig):
        raise AppError("Invalid WhatsApp webhook signature.", status_code=401, code="INVALID_WEBHOOK_SIGNATURE")

    payload = json.loads(raw_body.decode("utf-8") or "{}")
    org_id = _resolve_default_org_id(db)
    processed = 0
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            field = change.get("field")
            val = change.get("value") or {}
            msgs = val.get("messages") or []
            statuses = val.get("statuses") or []
            logger.info(
                "WhatsApp webhook event field=%s messages=%d statuses=%d types=%s",
                field,
                len(msgs),
                len(statuses),
                [m.get("type") for m in msgs],
            )
            for msg in msgs:
                sender = str(msg.get("from") or "whatsapp_user")
                mtype = msg.get("type")
                if mtype == "text":
                    body_text = str((msg.get("text") or {}).get("body") or "").strip()
                    if body_text:
                        conv = process_text_intake(
                            db=db,
                            text=body_text,
                            organization_id=org_id,
                            user=None,
                            channel="whatsapp",
                            preferred_language="auto",
                            external_contact_id=sender,
                        )
                        outbound = [m for m in conv.messages if m.direction == "outbound"]
                        if outbound and outbound[-1].raw_text:
                            send_whatsapp_text(sender, outbound[-1].raw_text)
                        processed += 1
                elif mtype in {"image", "document"}:
                    media_id = str((msg.get(mtype) or {}).get("id") or "")
                    if media_id:
                        data, mime_type, filename = download_whatsapp_media(media_id)
                        upload_dir = get_settings().UPLOAD_DIR.resolve()
                        upload_dir.mkdir(parents=True, exist_ok=True)
                        stored_name = f"{uuid.uuid4().hex}_{filename}"
                        target = upload_dir / stored_name
                        target.write_bytes(data)
                        doc = Document(
                            organization_id=org_id,
                            category="SUPPLIER_INVOICE",
                            original_filename=filename,
                            stored_filename=stored_name,
                            content_type=mime_type,
                            detected_mime_type=mime_type,
                            file_size_bytes=len(data),
                            storage_path=str(target),
                            sha256_checksum=hashlib.sha256(data).hexdigest(),
                            extraction_status="uploaded",
                        )
                        db.add(doc)
                        db.flush()
                        extraction = process_document_pipeline(db=db, document=doc, force=False)
                        db.commit()
                        send_whatsapp_text(
                            sender,
                            f"Document '{filename}' received (status: {extraction.processing_status}).",
                        )
                        processed += 1
                elif mtype == "audio":
                    media_id = str((msg.get("audio") or {}).get("id") or "")
                    if media_id:
                        data, mime_type, _ = download_whatsapp_media(media_id)
                        tr = transcribe_audio_bytes(data, mime_type, "auto")
                        conv = process_text_intake(
                            db=db,
                            text=tr.transcript or "unclear audio",
                            organization_id=org_id,
                            user=None,
                            channel="whatsapp",
                            preferred_language=tr.language,
                            external_contact_id=sender,
                        )
                        outbound = [m for m in conv.messages if m.direction == "outbound"]
                        if outbound and outbound[-1].raw_text:
                            send_whatsapp_text(sender, outbound[-1].raw_text)
                        processed += 1

    return {"status": "received", "processed_messages": processed}
