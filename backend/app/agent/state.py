"""The data that flows between LangGraph nodes.

`AgentState` is what each node reads and partially updates (a node returns only the keys it changes).
`AgentDeps` holds things nodes *use* but that are not conversation data (DB session, user, retriever,
LLM). It is passed through LangGraph's `config["configurable"]`, so it never ends up in prompts.
"""
from dataclasses import dataclass
from typing import Any, TypedDict

from sqlalchemy.orm import Session

from app.config import Settings
from app.llm.provider import LLMProvider
from app.models import User
from app.rag.retriever import HybridRetriever


class AgentState(TypedDict, total=False):
    # input
    message: str
    history: list[dict[str, str]]
    # routing
    intent: str
    route_source: str
    order_number: str | None
    product_query: str | None
    # RAG
    retrieved: list[Any]  # list[RetrievedChunk]
    evidence: dict[str, Any]
    # outcome
    escalation_reason: str | None
    response: str
    sources: list[dict[str, Any]]
    cards: list[dict[str, Any]]
    suggestions: list[str]
    trace: list[str]  # node names visited, shown in the admin view for transparency


@dataclass
class AgentDeps:
    db: Session
    user: User | None
    conversation_id: str | None
    retriever: HybridRetriever
    llm: LLMProvider | None
    settings: Settings
