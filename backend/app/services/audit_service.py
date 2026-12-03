from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import AuditLog


def record_audit_log(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: str,
    details: str | None = None,
    actor_name: str = "system",
    actor_id: UUID | None = None,
    organization_id: UUID | None = None,
) -> AuditLog:
    """Create an immutable audit log entry in the current DB transaction."""
    entry = AuditLog(
        actor_id=actor_id,
        organization_id=organization_id,
        actor_name=actor_name,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    )
    db.add(entry)
    return entry
