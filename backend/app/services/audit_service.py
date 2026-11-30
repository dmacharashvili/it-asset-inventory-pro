"""Audit trail: who created / updated / deleted what."""
from sqlalchemy.orm import Session

from app.debug import debug_print
from app.models import AuditLog


def log_action(db: Session, user_id: int | None, action: str, entity: str,
               entity_id: int | None = None, details: dict | None = None) -> None:
    """Add an audit row to the current transaction (caller commits)."""
    debug_print("audit", action=action, entity=entity, entity_id=entity_id)
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id, details=details))
