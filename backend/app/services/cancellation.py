"""Safe, deterministic order cancellation.

Flow (all enforced here, in plain Python — never in a prompt):
  1. check_and_issue(): ownership check -> eligibility rules -> issue a single-use token
  2. the customer clicks "Confirm" in the UI, which sends the token to POST /orders/{n}/cancel
  3. confirm(): validate token (hash, owner, order, expiry, unused) -> RE-CHECK eligibility
     -> cancel + restock + audit log, all in one transaction

The chat model can *ask* for a cancellation, but it can never produce a valid token, so it can
never cancel an order by itself. Typing "yes" in the chat does nothing (see agent/nodes.py).
"""
import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import as_utc, utcnow
from app.models import CancellationRequest, Inventory, Order, User
from app.services import audit
from app.services.orders import get_order_for_customer

CANCELLABLE_STATUSES = {"pending", "processing"}


@dataclass(frozen=True)
class Eligibility:
    eligible: bool
    code: str
    message: str


class CancellationError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def evaluate_eligibility(order: Order) -> Eligibility:
    """Pure function: the business rule, easy to unit-test."""
    if order.status == "cancelled":
        return Eligibility(False, "already_cancelled", "This order has already been cancelled.")
    if order.status == "shipped":
        return Eligibility(
            False, "already_shipped",
            "This order has already shipped, so it can no longer be cancelled. "
            "You can refuse delivery or request a return once it arrives.",
        )
    if order.status == "delivered":
        return Eligibility(
            False, "already_delivered",
            "This order has been delivered. Cancellation is not possible, but it may be eligible for a return.",
        )
    if order.status in CANCELLABLE_STATUSES:
        return Eligibility(True, "eligible", "This order has not shipped yet, so it can be cancelled.")
    return Eligibility(False, "unknown_status", "This order cannot be cancelled automatically.")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def check_eligibility(db: Session, order_number: str, customer: User) -> tuple[Order, Eligibility]:
    """Ownership check + deterministic rules + audit entry. Raises OrderNotFound."""
    order = get_order_for_customer(db, order_number, customer)
    eligibility = evaluate_eligibility(order)
    audit.record(
        db, actor=customer, action="cancellation_eligibility_checked", target_type="order",
        target_id=order.order_number, outcome="success" if eligibility.eligible else "denied",
        reason=eligibility.code,
    )
    db.commit()
    return order, eligibility


def issue_confirmation(db: Session, order: Order, customer: User) -> tuple[str, int]:
    """Create a single-use, expiring token for an order that was just found eligible. Returns (token, ttl)."""
    if order.customer_id != customer.id or not evaluate_eligibility(order).eligible:
        raise CancellationError("not_eligible", "This order cannot be cancelled.", 409)
    ttl = get_settings().cancellation_token_ttl_minutes
    # Only one live confirmation per order: older unused tokens are superseded.
    db.execute(
        update(CancellationRequest)
        .where(CancellationRequest.order_id == order.id, CancellationRequest.used_at.is_(None))
        .values(used_at=utcnow(), outcome="superseded")
    )
    token = secrets.token_urlsafe(32)
    db.add(
        CancellationRequest(
            token_hash=_hash_token(token),
            order_id=order.id,
            customer_id=customer.id,
            expires_at=utcnow() + timedelta(minutes=ttl),
        )
    )
    audit.record(
        db, actor=customer, action="cancellation_confirmation_issued", target_type="order",
        target_id=order.order_number, outcome="success", details={"expires_in_minutes": ttl},
    )
    db.commit()
    return token, ttl


def check_and_issue(db: Session, order_number: str, customer: User) -> tuple[Order, Eligibility, str | None, int | None]:
    """Convenience for the REST endpoint: check, and issue a token only when eligible."""
    order, eligibility = check_eligibility(db, order_number, customer)
    if not eligibility.eligible:
        return order, eligibility, None, None
    token, ttl = issue_confirmation(db, order, customer)
    return order, eligibility, token, ttl


def _validate_token(db: Session, order: Order, customer: User, token: str) -> CancellationRequest:
    if not token or len(token) > 200:
        raise CancellationError("invalid_token", "Invalid confirmation token.", 400)
    request = db.query(CancellationRequest).filter_by(token_hash=_hash_token(token)).one_or_none()
    if request is None or request.order_id != order.id or request.customer_id != customer.id:
        raise CancellationError("invalid_token", "Invalid confirmation token.", 400)
    if request.used_at is not None:
        raise CancellationError(
            "token_already_used", "This confirmation has already been used or replaced.", 409
        )
    if as_utc(request.expires_at) < utcnow():
        raise CancellationError(
            "token_expired", "This confirmation has expired. Please ask to cancel the order again.", 410
        )
    return request


def confirm(db: Session, order_number: str, customer: User, token: str) -> Order:
    order = get_order_for_customer(db, order_number, customer, for_update=True)
    try:
        request = _validate_token(db, order, customer, token)
    except CancellationError as exc:
        audit.record(
            db, actor=customer, action="order_cancel_rejected", target_type="order",
            target_id=order.order_number, outcome="denied", reason=exc.code,
        )
        db.commit()
        raise

    # Re-check: the order may have shipped between "check" and "confirm".
    eligibility = evaluate_eligibility(order)
    if not eligibility.eligible:
        request.used_at = utcnow()
        request.outcome = "rejected"
        audit.record(
            db, actor=customer, action="order_cancel_rejected", target_type="order",
            target_id=order.order_number, outcome="denied", reason=f"recheck_failed:{eligibility.code}",
        )
        db.commit()
        raise CancellationError(eligibility.code, eligibility.message, 409)

    now = utcnow()
    previous_status = order.status
    order.status = "cancelled"
    order.cancelled_at = now
    order.estimated_delivery = None
    for item in order.items:  # put the stock back
        inventory = db.get(Inventory, item.product_id)
        if inventory is not None:
            inventory.quantity += item.quantity
    request.used_at = now
    request.outcome = "confirmed"
    audit.record(
        db, actor=customer, action="order_cancelled", target_type="order", target_id=order.order_number,
        outcome="success", details={"previous_status": previous_status, "restocked_items": len(order.items)},
    )
    db.commit()
    return order


def decline(db: Session, order_number: str, customer: User, token: str) -> Order:
    order = get_order_for_customer(db, order_number, customer)
    request = _validate_token(db, order, customer, token)
    request.used_at = utcnow()
    request.outcome = "declined"
    audit.record(
        db, actor=customer, action="cancellation_declined", target_type="order",
        target_id=order.order_number, outcome="success", reason="Customer declined the confirmation",
    )
    db.commit()
    return order
