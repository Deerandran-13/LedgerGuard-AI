from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.models import Approval
from app.db.session import get_db
from app.schemas.approval import ApprovalDecisionRequest, ApprovalOut
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("", response_model=list[ApprovalOut])
def list_approvals(db: Session = Depends(get_db)) -> list[ApprovalOut]:
    """List human-in-the-loop approval items."""
    approvals = db.scalars(select(Approval).order_by(Approval.created_at.desc())).all()
    return [ApprovalOut.model_validate(item) for item in approvals]


@router.post("/{approval_id}/decision", response_model=ApprovalOut)
def decide_approval(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
) -> ApprovalOut:
    """Record a human reviewer's approve/reject decision (no automatic payment)."""
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise AppError("Approval record not found", status_code=404, code="NOT_FOUND")

    approval.decision = payload.decision
    approval.notes = payload.notes
    approval.decided_at = datetime.now(timezone.utc)

    record_audit_log(
        db=db,
        action=f"APPROVAL_{payload.decision.upper()}",
        entity_type="Approval",
        entity_id=str(approval.id),
        details=payload.notes or f"Human reviewer marked transaction {payload.decision}",
    )
    db.commit()
    db.refresh(approval)
    return ApprovalOut.model_validate(approval)
