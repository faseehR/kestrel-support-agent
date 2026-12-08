"""Human-escalation support tickets."""
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TICKET_STATUSES, SupportTicket, User
from app.services import audit

ESCALATION_REASONS = {
    "customer_requested",
    "insufficient_evidence",
    "tool_failure",
    "unclear_request",
    "manual",
}


def create_ticket(
    db: Session,
    *,
    customer: User | None,
    issue: str,
    summary: str,
    reason: str,
    conversation_id: str | None = None,
    contact_email: str | None = None,
) -> SupportTicket:
    if reason not in ESCALATION_REASONS:
        raise ValueError(f"Unknown escalation reason: {reason}")
    ticket = SupportTicket(
        customer_id=customer.id if customer else None,
        conversation_id=conversation_id,
        contact_email=contact_email or (customer.email if customer else None),
        issue=issue.strip()[:4000],
        summary=summary.strip()[:4000],
        escalation_reason=reason,
        status="open",
        ticket_number=f"TMP-{uuid.uuid4().hex[:12]}",  # unique placeholder until the id exists
    )
    db.add(ticket)
    db.flush()  # assigns ticket.id
    ticket.ticket_number = f"TCK-{ticket.id:06d}"
    audit.record(
        db, actor=customer, action="support_ticket_created", target_type="support_ticket",
        target_id=ticket.ticket_number, outcome="success", reason=reason,
    )
    db.commit()
    return ticket


def list_tickets(db: Session, customer: User | None = None, limit: int = 100) -> list[SupportTicket]:
    stmt = select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(limit)
    if customer is not None:
        stmt = stmt.where(SupportTicket.customer_id == customer.id)
    return list(db.scalars(stmt).all())


def update_status(db: Session, ticket_id: int, status: str, admin: User) -> SupportTicket | None:
    if status not in TICKET_STATUSES:
        raise ValueError("Invalid status")
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        return None
    previous = ticket.status
    ticket.status = status
    audit.record(
        db, actor=admin, action="support_ticket_status_changed", target_type="support_ticket",
        target_id=ticket.ticket_number, outcome="success", details={"from": previous, "to": status},
    )
    db.commit()
    return ticket


def ticket_to_dict(ticket: SupportTicket) -> dict[str, Any]:
    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "customer_id": ticket.customer_id,
        "conversation_id": ticket.conversation_id,
        "contact_email": ticket.contact_email,
        "issue": ticket.issue,
        "summary": ticket.summary,
        "escalation_reason": ticket.escalation_reason,
        "status": ticket.status,
        "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
    }
