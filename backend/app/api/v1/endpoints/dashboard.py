from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Approval, AuditLog, Invoice, Reconciliation
from app.db.session import get_db
from app.schemas.audit_log import AuditLogOut

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


class DashboardSummaryOut(BaseModel):
    total_invoices_processed: int
    pending_approvals: int
    verified_transactions: int
    flagged_transactions: int
    financial_discrepancy_amount: Decimal
    recent_activity: list[AuditLogOut]


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummaryOut:
    """Return live aggregated metrics from PostgreSQL/SQLAlchemy."""
    total_invoices = db.scalar(select(func.count(Invoice.id))) or 0
    pending_approvals = (
        db.scalar(select(func.count(Approval.id)).where(Approval.decision == "pending")) or 0
    )
    verified_transactions = (
        db.scalar(select(func.count(Reconciliation.id)).where(Reconciliation.status == "matched"))
        or 0
    )
    flagged_transactions = (
        db.scalar(select(func.count(Reconciliation.id)).where(Reconciliation.status == "flagged"))
        or 0
    )
    discrepancy_sum = db.scalar(select(func.sum(Reconciliation.discrepancy_amount))) or Decimal(
        "0.00"
    )

    recent_logs = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(10)
    ).all()

    return DashboardSummaryOut(
        total_invoices_processed=int(total_invoices),
        pending_approvals=int(pending_approvals),
        verified_transactions=int(verified_transactions),
        flagged_transactions=int(flagged_transactions),
        financial_discrepancy_amount=Decimal(discrepancy_sum).quantize(Decimal("0.01")),
        recent_activity=[AuditLogOut.model_validate(entry) for entry in recent_logs],
    )
