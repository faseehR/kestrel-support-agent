"""Customer-facing REST endpoints: products, own orders, cancellation, support tickets."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.rate_limit import rate_limit
from app.schemas import CancelRequest, TicketCreate
from app.security import get_current_user, get_optional_user
from app.services import cancellation, products, tickets
from app.services.orders import OrderNotFound, get_order_for_customer, list_orders_for_customer, order_to_dict

router = APIRouter(prefix="/api", tags=["store"])
NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")


@router.get("/products")
def get_products(q: str | None = Query(default=None, max_length=200), db: Session = Depends(get_db)) -> list[dict]:
    found = products.search_products(db, q, limit=20) if q else products.list_products(db)
    return [products.product_to_dict(p) for p in found]


@router.get("/products/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)) -> dict:
    product = products.get_product(db, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return products.product_to_dict(product)


@router.get("/orders")
def my_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    return [order_to_dict(o) for o in list_orders_for_customer(db, user)]


@router.get("/orders/{order_number}")
def my_order(order_number: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    try:
        return order_to_dict(get_order_for_customer(db, order_number, user))
    except OrderNotFound:
        raise NOT_FOUND


@router.post("/orders/{order_number}/cancellation-check")
def cancellation_check(order_number: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    try:
        order, eligibility, token, ttl = cancellation.check_and_issue(db, order_number, user)
    except OrderNotFound:
        raise NOT_FOUND
    return {"order_number": order.order_number, "eligible": eligibility.eligible, "code": eligibility.code,
            "message": eligibility.message, "confirmation_token": token, "expires_in_minutes": ttl}


@router.post("/orders/{order_number}/cancel")
def cancel_order(order_number: str, body: CancelRequest, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)) -> dict:
    try:
        order = cancellation.confirm(db, order_number, user, body.confirmation_token)
    except OrderNotFound:
        raise NOT_FOUND
    except cancellation.CancellationError as exc:
        raise HTTPException(exc.http_status, {"code": exc.code, "message": exc.message})
    return {"status": "cancelled", "message": f"Order {order.order_number} has been cancelled.",
            "order": order_to_dict(order)}


@router.post("/orders/{order_number}/cancel/decline")
def decline_cancellation(order_number: str, body: CancelRequest, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)) -> dict:
    try:
        order = cancellation.decline(db, order_number, user, body.confirmation_token)
    except OrderNotFound:
        raise NOT_FOUND
    except cancellation.CancellationError as exc:
        raise HTTPException(exc.http_status, {"code": exc.code, "message": exc.message})
    return {"status": "kept", "message": f"No problem — order {order.order_number} was not cancelled.",
            "order": order_to_dict(order)}


@router.post("/support-tickets", status_code=201, dependencies=[Depends(rate_limit)])
def create_ticket(body: TicketCreate, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)) -> dict:
    ticket = tickets.create_ticket(db, customer=user, issue=body.issue, summary=body.issue, reason="manual",
                                   conversation_id=None, contact_email=body.contact_email)
    return tickets.ticket_to_dict(ticket)


@router.get("/support-tickets")
def my_tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    scope = None if user.role == "admin" else user
    return [tickets.ticket_to_dict(t) for t in tickets.list_tickets(db, scope)]
