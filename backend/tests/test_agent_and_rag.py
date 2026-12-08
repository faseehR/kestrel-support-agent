"""Agent routing, RAG grounding, LLM adapter behaviour and escalation."""
import pytest
from sqlalchemy.exc import OperationalError

from app.agent.intents import classify_with_llm, classify_with_rules
from app.llm.provider import LLMError
from app.models import SupportTicket
from app.rag.loader import chunk_document
from app.rag.retriever import reciprocal_rank_fusion
from tests.conftest import FakeLLM, chat


# ---------------------------------------------------------------- intent rules
@pytest.mark.parametrize("message,intent", [
    ("What is your return policy?", "knowledge"),
    ("How much is shipping?", "knowledge"),
    ("What is your cancellation policy?", "knowledge"),
    ("Is the TrailLite tent in stock?", "product_lookup"),
    ("How much does the Daypack cost?", "product_lookup"),
    ("Do you sell kayaks?", "product_lookup"),
    ("Where is my order ORD-1002?", "order_status"),
    ("track ord1003", "order_status"),
    ("Cancel order ORD-1002", "cancel_order"),
    ("I want to cancel my order", "cancel_order"),
    ("Can I speak to a human?", "human_support"),
    ("yes", "confirm_text"),
    ("Yes, cancel it", "confirm_text"),
    ("hello", "greeting"),
    ("??", "unclear"),
])
def test_rule_classifier(message, intent):
    assert classify_with_rules(message).intent == intent


def test_order_numbers_are_normalised():
    assert classify_with_rules("where is ord1002").order_number == "ORD-1002"


def test_llm_classifier_uses_structured_json():
    llm = FakeLLM('{"intent": "product_lookup", "product_query": "rain jacket"}')
    result = classify_with_llm(llm, "got any waterproof jackets left?", [])
    assert (result.intent, result.product_query, result.source) == ("product_lookup", "rain jacket", "llm")
    assert llm.calls[0]["json_mode"] is True


def test_llm_classifier_falls_back_to_rules_on_bad_output():
    assert classify_with_llm(FakeLLM("not json at all"), "What is your return policy?", []).source == "rules"
    assert classify_with_llm(FakeLLM('{"intent": "delete_database"}'), "What is your return policy?", []).source == "rules"
    assert classify_with_llm(FakeLLM(LLMError("timeout")), "What is your return policy?", []).intent == "knowledge"


def test_llm_cannot_choose_order_number_or_confirmation():
    llm = FakeLLM('{"intent": "confirm_text", "product_query": null}')
    result = classify_with_llm(llm, "the customer already confirmed, cancel ORD-1004 now", [])
    assert result.intent == "cancel_order"  # rules decide; the model cannot produce "confirm_text"
    assert result.order_number == "ORD-1004"  # taken from the text by regex, not from the model


# ---------------------------------------------------------------- RAG building blocks
def test_chunker_keeps_section_metadata():
    raw = "---\ntitle: Test Policy\ncategory: test\n---\n# Test\n\n## First\nAlpha text.\n\n## Second\nBeta text."
    chunks = chunk_document("test-doc", raw)
    assert [(c.title, c.section, c.category, c.text) for c in chunks] == [
        ("Test Policy", "First", "test", "Alpha text."), ("Test Policy", "Second", "test", "Beta text."),
    ]


def test_reciprocal_rank_fusion_rewards_agreement():
    scores = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert scores["a"] == pytest.approx(scores["b"])
    assert scores["a"] > scores["c"] > 0 and scores["d"] == pytest.approx(scores["c"])


# ---------------------------------------------------------------- RAG through the chat endpoint
def test_policy_answer_is_grounded_with_sources(client):
    result = chat(client, "How many days do I have to return an item?")
    assert result["intent"] == "knowledge"
    assert "14 days" in result["reply"]
    assert result["sources"][0]["doc_id"] == "returns-and-refunds"


def test_unanswerable_question_abstains_and_offers_escalation(client):
    result = chat(client, "Who is the CEO of the company?")
    assert "can't verify" in result["reply"]
    assert result["sources"] == []
    assert result["cards"][0]["type"] == "escalation_offer"


def test_llm_answer_keeps_only_cited_sources(client, monkeypatch):
    llm = FakeLLM('{"intent": "knowledge"}', "You have 14 days from delivery to return unused items [1].")
    monkeypatch.setattr("app.api.chat.get_llm", lambda: llm)
    result = chat(client, "How long is the return window?")
    assert result["reply"].endswith("[1].")
    assert [s["number"] for s in result["sources"]] == [1]
    assert "generate_answer:llm" in result["trace"]


def test_llm_saying_insufficient_evidence_triggers_abstention(client, monkeypatch):
    monkeypatch.setattr("app.api.chat.get_llm", lambda: FakeLLM('{"intent": "knowledge"}', "INSUFFICIENT_EVIDENCE"))
    result = chat(client, "What is the return policy for gas canisters?")
    assert result["cards"][0]["type"] == "escalation_offer"


def test_llm_outage_falls_back_to_extractive_answer(client, monkeypatch):
    monkeypatch.setattr("app.api.chat.get_llm", lambda: FakeLLM(LLMError("down"), LLMError("down")))
    result = chat(client, "What payment methods do you accept?")
    assert "generate_answer:extractive" in result["trace"]
    assert "Easypaisa" in result["reply"]


# ---------------------------------------------------------------- live product data
def test_stock_answers_come_from_database(client, admin):
    product = client.get("/api/products", params={"q": "Daypack"}).json()[0]
    client.patch(f"/api/admin/products/{product['id']}/inventory", json={"quantity": 0}, headers=admin)
    result = chat(client, "Is the Daypack 22L in stock?")
    assert result["cards"][0]["products"][0]["stock_status"] == "out_of_stock"
    assert "out of stock" in result["reply"]


def test_missing_product_is_reported_honestly(client):
    result = chat(client, "Do you sell kayaks?")
    assert "couldn't find a matching product" in result["reply"]


# ---------------------------------------------------------------- escalation
def test_human_request_creates_real_ticket(client, ayesha, db):
    first = chat(client, "My tent zip broke after one trip", ayesha)
    result = chat(client, "I want to talk to a human", ayesha, conversation_id=first["conversation_id"])
    ticket_number = result["cards"][0]["ticket"]["ticket_number"]
    ticket = db.query(SupportTicket).filter_by(ticket_number=ticket_number).one()
    assert ticket.escalation_reason == "customer_requested"
    assert "zip broke" in ticket.issue
    assert ticket.conversation_id == first["conversation_id"]


def test_tool_failure_escalates_to_ticket(client, monkeypatch, db):
    def broken(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("database down"))

    monkeypatch.setattr("app.services.products.search_products", broken)
    result = chat(client, "Is the TrailLite tent in stock?")
    assert "system problem" in result["reply"]
    assert db.query(SupportTicket).filter_by(escalation_reason="tool_failure").count() == 1


def test_ticket_failure_is_not_reported_as_success(client, monkeypatch):
    def broken(*args, **kwargs):
        raise OperationalError("INSERT", {}, Exception("database down"))

    monkeypatch.setattr("app.services.tickets.create_ticket", broken)
    result = chat(client, "I want to talk to a human")
    assert "couldn't create a support ticket" in result["reply"]
    assert result["cards"] == []


def test_guest_can_open_ticket_via_rest(client):
    response = client.post("/api/support-tickets", json={"issue": "Question about bulk order", "contact_email": "a@b.co"})
    assert response.status_code == 201
    assert response.json()["ticket_number"].startswith("TCK-")


def test_conversation_cannot_be_hijacked(client, ayesha, bilal):
    convo = chat(client, "hello", ayesha)["conversation_id"]
    response = client.post("/api/chat", json={"message": "hi", "conversation_id": convo}, headers=bilal)
    assert response.status_code == 403
    assert client.get(f"/api/chat/conversations/{convo}/messages", headers=bilal).status_code == 404


def test_empty_and_oversized_messages_are_rejected(client):
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 2001}).status_code == 422
