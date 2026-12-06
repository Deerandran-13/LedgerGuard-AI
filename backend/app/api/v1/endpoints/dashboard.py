from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import Approval, AuditLog, Document, Invoice, Reconciliation, User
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
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    """Return live aggregated metrics scoped to the authenticated user's organization."""
    org_id = current_user.organization_id
    if org_id is not None:
        total_invoices = (
            db.scalar(
                select(func.count(Document.id)).where(
                    Document.organization_id == org_id,
                    Document.category.in_(["INVOICE", "SUPPLIER_INVOICE"]),
                )
            )
            or 0
        )
    else:
        total_invoices = db.scalar(select(func.count(Invoice.id))) or 0

    app_query = select(func.count(Approval.id)).join(Reconciliation).where(Approval.decision == "pending")
    ver_query = select(func.count(Reconciliation.id)).where(Reconciliation.status == "matched")
    flg_query = select(func.count(Reconciliation.id)).where(Reconciliation.status == "flagged")
    disc_query = select(func.sum(Reconciliation.discrepancy_amount))
    log_query = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(10)

    if org_id is not None:
        app_query = app_query.where(Reconciliation.organization_id == org_id)
        ver_query = ver_query.where(Reconciliation.organization_id == org_id)
        flg_query = flg_query.where(Reconciliation.organization_id == org_id)
        disc_query = disc_query.where(Reconciliation.organization_id == org_id)
        log_query = log_query.where(AuditLog.organization_id == org_id)

    pending_approvals = db.scalar(app_query) or 0
    verified_transactions = db.scalar(ver_query) or 0
    flagged_transactions = db.scalar(flg_query) or 0
    discrepancy_sum = db.scalar(disc_query) or Decimal("0.00")
    recent_logs = db.scalars(log_query).all()

    return DashboardSummaryOut(
        total_invoices_processed=int(total_invoices),
        pending_approvals=int(pending_approvals),
        verified_transactions=int(verified_transactions),
        flagged_transactions=int(flagged_transactions),
        financial_discrepancy_amount=Decimal(discrepancy_sum).quantize(Decimal("0.01")),
        recent_activity=[AuditLogOut.model_validate(entry) for entry in recent_logs],
    )
