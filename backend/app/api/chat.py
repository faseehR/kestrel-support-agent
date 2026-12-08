import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agent.graph import run_agent
from app.agent.state import AgentDeps
from app.config import get_settings
from app.db import get_db
from app.llm.provider import get_llm
from app.models import Conversation, User
from app.rag.index import get_index
from app.rate_limit import rate_limit
from app.schemas import ChatRequest, ChatResponse
from app.security import get_optional_user
from app.services import conversations

router = APIRouter(prefix="/api/chat", tags=["chat"])
logger = logging.getLogger(__name__)


@router.post("", response_model=ChatResponse, dependencies=[Depends(rate_limit)])
def chat(body: ChatRequest, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user)) -> ChatResponse:
    try:
        conversation = conversations.get_or_create(db, body.conversation_id, user)
    except conversations.ConversationAccessError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This conversation belongs to another session")

    history = conversations.recent_history(db, conversation.id)
    conversations.add_message(db, conversation, "user", body.message)
    deps = AgentDeps(db=db, user=user, conversation_id=conversation.id, retriever=get_index(),
                     llm=get_llm(), settings=get_settings())
    try:
        result = run_agent(body.message, history, deps)
    except Exception:  # last-resort guard: never leak a stack trace to the customer
        logger.exception("Agent run failed")
        db.rollback()
        result = {"reply": "Sorry, something went wrong on our side. Please try again, or ask to talk to a human.",
                  "intent": "error", "sources": [], "cards": [], "suggestions": ["Talk to a human"], "trace": ["error"]}

    # Persist the reply. The cancellation token is NOT stored in message history.
    stored_cards = [{k: v for k, v in card.items() if k != "confirmation_token"} for card in result["cards"]]
    conversations.add_message(
        db, conversation, "assistant", result["reply"], intent=result["intent"],
        meta={"sources": result["sources"], "cards": stored_cards, "trace": result["trace"],
              "route_source": result.get("route_source"), "evidence": result.get("evidence")},
    )
    return ChatResponse(conversation_id=conversation.id, reply=result["reply"], intent=result["intent"],
                        sources=result["sources"], cards=result["cards"], suggestions=result["suggestions"],
                        trace=result["trace"])


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: str, db: Session = Depends(get_db),
                          user: User | None = Depends(get_optional_user)) -> list[dict]:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != (user.id if user else None):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return [conversations.message_to_dict(m) for m in conversation.messages]
