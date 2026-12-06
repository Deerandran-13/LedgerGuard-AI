from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import get_current_user, require_roles
from app.db.models import Approval, Reconciliation, User
from app.db.session import get_db
from app.schemas.analytics import ApprovalQueueItemOut
from app.schemas.approval import ApprovalDecisionRequest, ApprovalOut
from app.services.analytics_service import get_enriched_approval_queue
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("/queue", response_model=list[ApprovalQueueItemOut])
def approval_queue(
    status_filter: str | None = Query(default=None, alias="status"),
    outcome: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalQueueItemOut]:
    """List enriched approval queue items with search and filters."""
    return get_enriched_approval_queue(
        db=db,
        organization_id=current_user.organization_id,
        status_filter=status_filter,
        outcome_filter=outcome,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/pending", response_model=list[ApprovalQueueItemOut])
def pending_approvals(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalQueueItemOut]:
    """List only pending approvals scoped to the user's organization."""
    return get_enriched_approval_queue(
        db=db,
        organization_id=current_user.organization_id,
        status_filter="pending",
        limit=limit,
        offset=offset,
    )


@router.get("", response_model=list[ApprovalOut])
def list_approvals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    """List human-in-the-loop approval items scoped to the user's organization."""
    query = select(Approval).join(Reconciliation).order_by(Approval.created_at.desc())
    if current_user.organization_id is not None:
        query = query.where(Reconciliation.organization_id == current_user.organization_id)
    approvals = db.scalars(query).all()
    return [ApprovalOut.model_validate(item) for item in approvals]


@router.post("/{approval_id}/decision", response_model=ApprovalOut)
def decide_approval(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER")),
    db: Session = Depends(get_db),
) -> ApprovalOut:
    """Record an authenticated FINANCE_MANAGER or ADMIN approve/reject decision."""
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise AppError("Approval record not found", status_code=404, code="NOT_FOUND")

    rec = db.get(Reconciliation, approval.reconciliation_id)
    if (
        rec is not None
        and current_user.organization_id is not None
        and rec.organization_id != current_user.organization_id
    ):
        raise AppError(
            "Access denied to approval in another organization.",
            status_code=403,
            code="FORBIDDEN_CROSS_ORG",
        )
    if approval.decision in {"approved", "rejected"}:
        raise AppError(
            f"Approval already finalized as '{approval.decision}'.",
            status_code=409,
            code="APPROVAL_ALREADY_FINALIZED",
        )

    approval.reviewer_id = current_user.id
    approval.decision = payload.decision
    approval.notes = payload.notes
    approval.decided_at = datetime.now(timezone.utc)

    if rec is not None:
        rec.reviewed_by = current_user.email
        rec.review_decision = payload.decision
        rec.review_notes = payload.notes
        rec.reviewed_at = approval.decided_at

    record_audit_log(
        db=db,
        actor_id=current_user.id,
        actor_name=current_user.email,
        organization_id=current_user.organization_id,
        action=f"APPROVAL_{payload.decision.upper()}",
        entity_type="Approval",
        entity_id=str(approval.id),
        details=payload.notes or f"Human reviewer {current_user.email} marked {payload.decision}",
    )
    db.commit()
    db.refresh(approval)
    return ApprovalOut.model_validate(approval)
