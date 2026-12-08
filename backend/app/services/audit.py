"""Audit logging for sensitive actions.

`record()` only *adds* the row to the session; the caller commits it together with the business
change, so the audit entry and the change succeed or fail as one transaction.
"""
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog, User


def actor_type_for(user: User | None) -> str:
    if user is None:
        return "anonymous"
    return "admin" if user.role == "admin" else "customer"


def record(
    db: Session,
    *,
    actor: User | None,
    action: str,
    target_type: str,
    outcome: str,
    target_id: str | None = None,
    reason: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor.id if actor else None,
        actor_type=actor_type_for(actor),
        action=action,
        target_type=target_type,
        target_id=target_id,
        outcome=outcome,
        reason=reason,
        details=details,
    )
    db.add(entry)
    return entry
