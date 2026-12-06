from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError
from app.core.security import get_current_user, require_roles
from app.db.models import Discrepancy, Reconciliation, User
from app.db.session import get_db
from app.schemas.reconciliation import (
    DiscrepancyOut,
    ReconciliationOut,
    ReconciliationReviewRequest,
    ReconciliationRunRequest,
    ReconciliationRunResponse,
)
from app.services.reconciliation_service import (
    review_reconciliation,
    run_document_three_way_reconciliation,
    run_reconciliation_batch,
)

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


def _get_org_reconciliation(
    db: Session, reconciliation_id: UUID, current_user: User
) -> Reconciliation:
    rec = db.scalar(
        select(Reconciliation)
        .options(selectinload(Reconciliation.discrepancies))
        .where(Reconciliation.id == reconciliation_id)
    )
    if rec is None:
        raise AppError("Reconciliation record not found", status_code=404, code="NOT_FOUND")
    if current_user.organization_id is not None and rec.organization_id != current_user.organization_id:
        raise AppError(
            "Access denied to reconciliation in another organization.",
            status_code=403,
            code="FORBIDDEN_CROSS_ORG",
        )
    return rec


@router.get("", response_model=list[ReconciliationOut])
def list_reconciliations(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReconciliationOut]:
    """List three-way reconciliation records scoped to the user's organization."""
    query = (
        select(Reconciliation)
        .options(selectinload(Reconciliation.discrepancies))
        .order_by(Reconciliation.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if current_user.organization_id is not None:
        query = query.where(Reconciliation.organization_id == current_user.organization_id)
    records = db.scalars(query).all()
    return [ReconciliationOut.model_validate(rec) for rec in records]


@router.get("/{reconciliation_id}", response_model=ReconciliationOut)
def get_reconciliation(
    reconciliation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReconciliationOut:
    """Get full details of a single three-way reconciliation record."""
    rec = _get_org_reconciliation(db, reconciliation_id, current_user)
    return ReconciliationOut.model_validate(rec)


@router.get("/{reconciliation_id}/discrepancies", response_model=list[DiscrepancyOut])
def list_reconciliation_discrepancies(
    reconciliation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DiscrepancyOut]:
    """List discrepancy findings for a specific reconciliation record."""
    _get_org_reconciliation(db, reconciliation_id, current_user)
    items = db.scalars(
        select(Discrepancy)
        .where(Discrepancy.reconciliation_id == reconciliation_id)
        .order_by(Discrepancy.created_at.asc())
    ).all()
    return [DiscrepancyOut.model_validate(d) for d in items]


@router.post("/run", response_model=ReconciliationRunResponse)
async def trigger_reconciliation(
    payload: ReconciliationRunRequest | None = None,
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> ReconciliationRunResponse:
    """Execute three-way matching on extracted documents (Day 3) or legacy ORM invoices (Day 1)."""
    if payload and any(
        [payload.po_document_id, payload.grn_document_id, payload.invoice_document_id]
    ):
        rec = await run_in_threadpool(
            run_document_three_way_reconciliation,
            db,
            po_document_id=payload.po_document_id,
            grn_document_id=payload.grn_document_id,
            invoice_document_id=payload.invoice_document_id,
            organization_id=current_user.organization_id,
            actor_id=current_user.id,
            actor_name=current_user.email,
            use_sie=payload.use_sie,
            price_tolerance_pct=payload.price_tolerance_pct,
            qty_tolerance_pct=payload.qty_tolerance_pct,
        )
        return ReconciliationRunResponse(
            processed_count=1,
            reconciliations=[ReconciliationOut.model_validate(rec)],
        )

    invoice_id = payload.invoice_id if payload else None
    results = run_reconciliation_batch(db=db, invoice_id=invoice_id)
    for rec in results:
        if rec.organization_id is None and current_user.organization_id is not None:
            rec.organization_id = current_user.organization_id
    db.commit()
    return ReconciliationRunResponse(
        processed_count=len(results),
        reconciliations=[ReconciliationOut.model_validate(rec) for rec in results],
    )


@router.post("/{reconciliation_id}/review", response_model=ReconciliationOut)
def submit_reconciliation_review(
    reconciliation_id: UUID,
    payload: ReconciliationReviewRequest,
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER")),
    db: Session = Depends(get_db),
) -> ReconciliationOut:
    """Record an authenticated FINANCE_MANAGER or ADMIN review decision."""
    rec = review_reconciliation(
        db=db,
        reconciliation_id=reconciliation_id,
        reviewer_name=current_user.email,
        decision=payload.decision,
        notes=payload.notes,
        reviewer_id=current_user.id,
        organization_id=current_user.organization_id,
    )
    return ReconciliationOut.model_validate(rec)
