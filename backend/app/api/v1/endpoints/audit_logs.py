from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import AuditLog, User
from app.db.session import get_db
from app.schemas.audit_log import AuditLogOut

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    """List audit trail entries scoped to the authenticated user's organization."""
    query = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)
    if current_user.organization_id is not None:
        query = query.where(AuditLog.organization_id == current_user.organization_id)
    logs = db.scalars(query).all()
    return [AuditLogOut.model_validate(entry) for entry in logs]
