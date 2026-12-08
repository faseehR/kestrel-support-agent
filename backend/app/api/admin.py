"""Admin / support-staff endpoints. Every route requires an admin token (require_admin)."""
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import AuditLog, Conversation, Inventory, Message, Product, SupportTicket, User
from app.rag.index import build_index, index_status
from app.schemas import InventoryUpdate, ProductUpdate, TicketStatusUpdate
from app.security import require_admin
from app.seed import reset_and_seed
from app.services import audit, products, tickets
from app.services.orders import list_recent_orders, order_to_dict

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/metrics")
def metrics(db: Session = Depends(get_db)) -> dict:
    since = utcnow() - timedelta(hours=24)
    intents = db.execute(
        select(Message.intent, func.count()).where(Message.role == "assistant").group_by(Message.intent)
    ).all()
    escalations = db.execute(
        select(SupportTicket.escalation_reason, func.count()).group_by(SupportTicket.escalation_reason)
    ).all()
    audit_outcomes = db.execute(select(AuditLog.outcome, func.count()).group_by(AuditLog.outcome)).all()
    return {
        "conversations": db.scalar(select(func.count()).select_from(Conversation)) or 0,
        "customer_messages": db.scalar(select(func.count()).select_from(Message).where(Message.role == "user")) or 0,
        "customer_messages_24h": db.scalar(
            select(func.count()).select_from(Message).where(Message.role == "user", Message.created_at >= since)
        ) or 0,
        "intents": {intent or "unknown": count for intent, count in intents},
        "tickets_total": db.scalar(select(func.count()).select_from(SupportTicket)) or 0,
        "tickets_open": db.scalar(
            select(func.count()).select_from(SupportTicket).where(SupportTicket.status.in_(("open", "in_progress")))
        ) or 0,
        "escalations_by_reason": dict(escalations),
        "orders_cancelled_via_agent": db.scalar(
            select(func.count()).select_from(AuditLog).where(AuditLog.action == "order_cancelled")
        ) or 0,
        "audit_outcomes": dict(audit_outcomes),
        "products_out_of_stock": db.scalar(
            select(func.count()).select_from(Inventory).where(Inventory.quantity == 0)
        ) or 0,
        "knowledge_index": index_status(),
        "llm_mode": "llm" if get_settings().llm_enabled else "offline (rules + extractive answers)",
    }


@router.get("/products")
def admin_products(db: Session = Depends(get_db)) -> list[dict]:
    return [products.product_to_dict(p) for p in products.list_products(db, include_inactive=True)]


@router.patch("/products/{product_id}/inventory")
def update_inventory(product_id: int, body: InventoryUpdate, db: Session = Depends(get_db),
                     admin: User = Depends(require_admin)) -> dict:
    inventory = db.get(Inventory, product_id)
    if inventory is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    previous = inventory.quantity
    inventory.quantity = body.quantity
    audit.record(db, actor=admin, action="inventory_updated", target_type="product", target_id=str(product_id),
                 outcome="success", details={"from": previous, "to": body.quantity})
    db.commit()
    return products.product_to_dict(db.get(Product, product_id))


@router.patch("/products/{product_id}")
def update_product(product_id: int, body: ProductUpdate, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)) -> dict:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    changes = {}
    if body.price is not None:
        changes["price"] = {"from": float(product.price), "to": body.price}
        product.price = Decimal(str(body.price))
    if body.is_active is not None:
        changes["is_active"] = {"from": product.is_active, "to": body.is_active}
        product.is_active = body.is_active
    audit.record(db, actor=admin, action="product_updated", target_type="product", target_id=str(product_id),
                 outcome="success", details=changes)
    db.commit()
    return products.product_to_dict(product)


@router.get("/orders")
def admin_orders(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    return [{**order_to_dict(o), "customer_name": o.customer.full_name, "customer_email": o.customer.email}
            for o in list_recent_orders(db, limit)]


@router.get("/tickets")
def admin_tickets(db: Session = Depends(get_db)) -> list[dict]:
    return [tickets.ticket_to_dict(t) for t in tickets.list_tickets(db)]


@router.patch("/tickets/{ticket_id}")
def admin_update_ticket(ticket_id: int, body: TicketStatusUpdate, db: Session = Depends(get_db),
                        admin: User = Depends(require_admin)) -> dict:
    ticket = tickets.update_status(db, ticket_id, body.status, admin)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    return tickets.ticket_to_dict(ticket)


@router.get("/audit-logs")
def audit_logs(db: Session = Depends(get_db), limit: int = Query(100, ge=1, le=500)) -> list[dict]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [{"id": r.id, "actor_user_id": r.actor_user_id, "actor_type": r.actor_type, "action": r.action,
             "target_type": r.target_type, "target_id": r.target_id, "outcome": r.outcome, "reason": r.reason,
             "details": r.details, "created_at": r.created_at.isoformat()} for r in rows]


@router.get("/conversations")
def admin_conversations(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    rows = db.scalars(
        select(Conversation).options(selectinload(Conversation.messages))
        .order_by(Conversation.updated_at.desc()).limit(limit)
    ).all()
    users = {u.id: u for u in db.scalars(select(User)).all()}
    result = []
    for c in rows:
        first_user_msg = next((m.content for m in c.messages if m.role == "user"), "")
        result.append({
            "id": c.id,
            "customer": users[c.user_id].full_name if c.user_id in users else "Guest",
            "message_count": len(c.messages),
            "preview": first_user_msg[:120],
            "updated_at": c.updated_at.isoformat(),
        })
    return result


@router.get("/conversations/{conversation_id}")
def admin_conversation(conversation_id: str, db: Session = Depends(get_db)) -> list[dict]:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return [{"id": m.id, "role": m.role, "content": m.content, "intent": m.intent, "meta": m.meta or {},
             "created_at": m.created_at.isoformat()} for m in conversation.messages]


@router.post("/reindex")
def reindex(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict:
    build_index()
    audit.record(db, actor=admin, action="knowledge_base_reindexed", target_type="knowledge_base", outcome="success",
                 details=index_status())
    db.commit()
    return index_status()


@router.post("/reset-demo")
def reset_demo(db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> dict:
    if not get_settings().demo_mode:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Demo reset is disabled")
    # This request's own session still holds a read lock on `users` (from the admin check).
    # On PostgreSQL, DROP TABLE would wait for that lock forever, so release it first.
    db.close()
    reset_and_seed()  # drops ALL data and recreates the synthetic demo data
    return {"status": "reset", "message": "Demo data restored. Please sign in again."}
