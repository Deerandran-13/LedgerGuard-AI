from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError
from app.core.security import get_current_user, require_roles
from app.db.models import AgentConversation, PendingClarification, User
from app.db.session import get_db
from app.schemas.agent_channel import (
    AgentConversationOut,
    AgentTextIntakeRequest,
    ClarificationAnswerRequest,
    PendingClarificationOut,
)
from app.schemas.document import DocumentCategory
from app.services.agent_orchestrator import (
    answer_clarification,
    process_document_intake,
    process_text_intake,
    process_voice_intake,
)

router = APIRouter(prefix="/agent", tags=["Multi-Channel Agent"])


@router.get("/conversations", response_model=list[AgentConversationOut])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AgentConversationOut]:
    query = (
        select(AgentConversation)
        .options(
            selectinload(AgentConversation.messages),
            selectinload(AgentConversation.clarifications),
        )
        .order_by(AgentConversation.created_at.desc())
        .limit(50)
    )
    if current_user.organization_id is not None:
        query = query.where(AgentConversation.organization_id == current_user.organization_id)
    return [AgentConversationOut.model_validate(c) for c in db.scalars(query).all()]


@router.get("/conversations/{conversation_id}", response_model=AgentConversationOut)
def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentConversationOut:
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
    if current_user.organization_id is not None and conv.organization_id != current_user.organization_id:
        raise AppError("Access denied.", status_code=403, code="FORBIDDEN_CROSS_ORG")
    return AgentConversationOut.model_validate(conv)


@router.get("/clarifications", response_model=list[PendingClarificationOut])
def list_clarifications(
    status_filter: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PendingClarificationOut]:
    query = select(PendingClarification).order_by(PendingClarification.created_at.desc()).limit(100)
    if current_user.organization_id is not None:
        query = query.where(PendingClarification.organization_id == current_user.organization_id)
    if status_filter:
        query = query.where(PendingClarification.status == status_filter)
    return [PendingClarificationOut.model_validate(c) for c in db.scalars(query).all()]


@router.post("/intake/text", response_model=AgentConversationOut)
def intake_text(
    payload: AgentTextIntakeRequest,
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> AgentConversationOut:
    conv = process_text_intake(
        db=db,
        text=payload.text,
        organization_id=current_user.organization_id,
        user=current_user,
        channel=payload.channel,
        preferred_language=payload.preferred_language,
        external_contact_id=payload.external_contact_id,
        conversation_id=payload.conversation_id,
        po_document_id=payload.po_document_id,
        grn_document_id=payload.grn_document_id,
    )
    return AgentConversationOut.model_validate(conv)


@router.post("/intake/voice", response_model=AgentConversationOut)
async def intake_voice(
    file: UploadFile = File(...),
    preferred_language: str = Form("auto"),
    transcript_override: str | None = Form(None),
    conversation_id: UUID | None = Form(None),
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> AgentConversationOut:
    conv = await process_voice_intake(
        db=db,
        file=file,
        organization_id=current_user.organization_id,
        user=current_user,
        preferred_language=preferred_language,
        transcript_override=transcript_override,
        conversation_id=conversation_id,
    )
    return AgentConversationOut.model_validate(conv)


@router.post("/intake/document", response_model=AgentConversationOut)
async def intake_document(
    file: UploadFile = File(...),
    category: DocumentCategory = Form("SUPPLIER_INVOICE"),
    preferred_language: str = Form("en"),
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> AgentConversationOut:
    conv = await process_document_intake(
        db=db,
        file=file,
        category=category,
        organization_id=current_user.organization_id,
        user=current_user,
        preferred_language=preferred_language,
    )
    return AgentConversationOut.model_validate(conv)


@router.post("/clarifications/{clarification_id}/answer", response_model=AgentConversationOut)
def submit_clarification_answer(
    clarification_id: UUID,
    payload: ClarificationAnswerRequest,
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> AgentConversationOut:
    conv = answer_clarification(
        db=db,
        clarification_id=clarification_id,
        answer_text=payload.answer_text,
        organization_id=current_user.organization_id,
        user=current_user,
        preferred_language=payload.preferred_language,
    )
    return AgentConversationOut.model_validate(conv)
