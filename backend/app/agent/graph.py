"""The LangGraph workflow: nodes + edges (see docs/ARCHITECTURE.md for the diagram).

START -> validate_input -> classify_intent --(route_by_intent)-->
    knowledge      -> retrieve_knowledge -> check_evidence -> generate_answer | respond_no_evidence
    product_lookup -> lookup_products
    order_status   -> verify_customer -> lookup_order
    cancel_order   -> verify_customer -> check_order_eligibility -> request_confirmation
    human_support  -> create_support_ticket
    other          -> respond_simple
Any tool failure  -> create_support_ticket.   Everything ends in format_response -> END.

Note: there is deliberately NO node that cancels an order. The mutation lives behind
POST /api/orders/{n}/cancel and requires the server-issued token, so no chat message — and no
model output — can trigger it.
"""
from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent import nodes
from app.agent.state import AgentDeps, AgentState


def _after_tool(state: AgentState) -> str:
    return "create_support_ticket" if state.get("escalation_reason") else "format_response"


def build_graph():
    graph = StateGraph(AgentState)
    for name in (
        "validate_input", "classify_intent", "retrieve_knowledge", "check_evidence", "generate_answer",
        "respond_no_evidence", "lookup_products", "verify_customer", "lookup_order", "check_order_eligibility",
        "request_confirmation", "create_support_ticket", "respond_simple", "format_response",
    ):
        graph.add_node(name, getattr(nodes, name))

    graph.add_edge(START, "validate_input")
    graph.add_edge("validate_input", "classify_intent")
    graph.add_conditional_edges("classify_intent", nodes.route_by_intent, [
        "retrieve_knowledge", "lookup_products", "verify_customer", "create_support_ticket", "respond_simple",
    ])
    graph.add_edge("retrieve_knowledge", "check_evidence")
    graph.add_conditional_edges("check_evidence", nodes.route_after_evidence,
                                ["generate_answer", "respond_no_evidence", "create_support_ticket"])
    graph.add_edge("generate_answer", "format_response")
    graph.add_edge("respond_no_evidence", "format_response")
    graph.add_conditional_edges("lookup_products", _after_tool, ["create_support_ticket", "format_response"])
    graph.add_conditional_edges("verify_customer", nodes.route_after_verify,
                                ["lookup_order", "check_order_eligibility", "format_response", "create_support_ticket"])
    graph.add_conditional_edges("lookup_order", _after_tool, ["create_support_ticket", "format_response"])
    graph.add_conditional_edges("check_order_eligibility", nodes.route_after_eligibility,
                                ["request_confirmation", "format_response", "create_support_ticket"])
    graph.add_conditional_edges("request_confirmation", _after_tool, ["create_support_ticket", "format_response"])
    graph.add_edge("create_support_ticket", "format_response")
    graph.add_edge("respond_simple", "format_response")
    graph.add_edge("format_response", END)
    return graph.compile()


@lru_cache
def get_graph():
    return build_graph()


def run_agent(message: str, history: list[dict[str, str]], deps: AgentDeps) -> dict[str, Any]:
    state = get_graph().invoke(
        {"message": message, "history": history, "trace": []},
        config={"configurable": {"deps": deps}},
    )
    return {
        "reply": state["response"],
        "intent": state.get("intent", "unclear"),
        "route_source": state.get("route_source", "rules"),
        "sources": state.get("sources", []),
        "cards": state.get("cards", []),
        "suggestions": state.get("suggestions", []),
        "trace": state.get("trace", []),
        "evidence": state.get("evidence"),
    }
