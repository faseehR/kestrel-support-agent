"""Order lookups with ownership enforcement.

`get_order_for_customer` is the single gate for customer order access. It returns the same
"not found" error whether the order does not exist or belongs to someone else, so an attacker
cannot discover which order numbers exist (no "enumeration").
"""
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Order, OrderItem, User
from app.services import audit

ORDER_NUMBER_RE = re.compile(r"\bORD-?(\d{4,6})\b", re.IGNORECASE)


class OrderNotFound(Exception):
    """Raised when an order does not exist OR the caller is not allowed to see it."""


def normalise_order_number(raw: str) -> str | None:
    """'ord1002', 'ORD-1002' -> 'ORD-1002'. Returns None for anything that is not an order number."""
    match = ORDER_NUMBER_RE.fullmatch(raw.strip()) if raw else None
    return f"ORD-{match.group(1)}" if match else None


def find_order_number(text: str) -> str | None:
    match = ORDER_NUMBER_RE.search(text or "")
    return f"ORD-{match.group(1)}" if match else None


def _load_order(db: Session, order_number: str, for_update: bool = False) -> Order | None:
    stmt = (
        select(Order)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
        .where(Order.order_number == order_number)
    )
    if for_update:
        stmt = stmt.with_for_update()  # row lock on PostgreSQL; ignored by SQLite
    return db.scalar(stmt)


def get_order_for_customer(db: Session, order_number: str, customer: User, for_update: bool = False) -> Order:
    normalised = normalise_order_number(order_number)
    if normalised is None:
        raise OrderNotFound()
    order = _load_order(db, normalised, for_update=for_update)
    if order is None:
        raise OrderNotFound()
    if order.customer_id != customer.id:
        audit.record(
            db, actor=customer, action="order_access_denied", target_type="order",
            target_id=normalised, outcome="denied", reason="Order belongs to a different customer",
        )
        db.commit()
        raise OrderNotFound()
    return order


def get_order_any(db: Session, order_number: str) -> Order | None:
    """Admin-only helper (callers must check the admin role first)."""
    normalised = normalise_order_number(order_number)
    return _load_order(db, normalised) if normalised else None


def list_orders_for_customer(db: Session, customer: User) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items).selectinload(OrderItem.product))
            .where(Order.customer_id == customer.id)
            .order_by(Order.created_at.desc())
        ).all()
    )


def list_recent_orders(db: Session, limit: int = 50) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items).selectinload(OrderItem.product), selectinload(Order.customer))
            .order_by(Order.created_at.desc())
            .limit(limit)
        ).all()
    )


def order_to_dict(order: Order) -> dict[str, Any]:
    return {
        "order_number": order.order_number,
        "status": order.status,
        "total": float(order.total),
        "currency": order.currency,
        "shipping_city": order.shipping_city,
        "tracking_number": order.tracking_number,
        "estimated_delivery": order.estimated_delivery.isoformat() if order.estimated_delivery else None,
        "created_at": order.created_at.isoformat(),
        "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
        "items": [
            {
                "product_id": item.product_id,
                "name": item.product.name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
            }
            for item in order.items
        ],
    }
