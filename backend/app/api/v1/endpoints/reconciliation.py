from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Reconciliation
from app.db.session import get_db
from app.schemas.reconciliation import (
    ReconciliationOut,
    ReconciliationRunRequest,
    ReconciliationRunResponse,
)
from app.services.reconciliation_service import run_reconciliation_batch

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


@router.get("", response_model=list[ReconciliationOut])
def list_reconciliations(db: Session = Depends(get_db)) -> list[ReconciliationOut]:
    """List three-way reconciliation records with their discrepancy findings."""
    records = db.scalars(
        select(Reconciliation)
        .options(selectinload(Reconciliation.discrepancies))
        .order_by(Reconciliation.created_at.desc())
    ).all()
    return [ReconciliationOut.model_validate(rec) for rec in records]


@router.post("/run", response_model=ReconciliationRunResponse)
def trigger_reconciliation(
    payload: ReconciliationRunRequest | None = None,
    db: Session = Depends(get_db),
) -> ReconciliationRunResponse:
    """Execute deterministic three-way matching for pending or specified invoices."""
    invoice_id = payload.invoice_id if payload else None
    results = run_reconciliation_batch(db=db, invoice_id=invoice_id)
    return ReconciliationRunResponse(
        processed_count=len(results),
        reconciliations=[ReconciliationOut.model_validate(rec) for rec in results],
    )
