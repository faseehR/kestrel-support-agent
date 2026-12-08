"""Conversation + message persistence (chat history lives in PostgreSQL)."""
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Conversation, Message, User


class ConversationAccessError(Exception):
    pass


def get_or_create(db: Session, conversation_id: str | None, user: User | None) -> Conversation:
    user_id = user.id if user else None
    if conversation_id:
        conversation = db.get(Conversation, conversation_id)
        if conversation is not None:
            if conversation.user_id != user_id:
                # A user may only continue their own conversation.
                raise ConversationAccessError()
            return conversation
    conversation = Conversation(id=str(uuid.uuid4()), user_id=user_id)
    db.add(conversation)
    db.commit()
    return conversation


def add_message(
    db: Session, conversation: Conversation, role: str, content: str,
    intent: str | None = None, meta: dict[str, Any] | None = None,
) -> Message:
    message = Message(conversation_id=conversation.id, role=role, content=content, intent=intent, meta=meta)
    db.add(message)
    conversation.updated_at = utcnow()
    db.commit()
    return message


def recent_history(db: Session, conversation_id: str, limit: int = 6) -> list[dict[str, str]]:
    rows = db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id.desc()).limit(limit)
    ).all()
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


def message_to_dict(message: Message) -> dict[str, Any]:
    return {
        "id": message.id,
        "role": message.role,
        "content": message.content,
        "intent": message.intent,
        "meta": message.meta or {},
        "created_at": message.created_at.isoformat(),
    }
