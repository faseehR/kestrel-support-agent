"""Order ownership and the safe cancellation workflow — the security-critical part of the project."""
from datetime import timedelta

from app.db import utcnow
from app.models import AuditLog, CancellationRequest, Inventory, Message, Order, Product
from tests.conftest import chat


# ---------------------------------------------------------------- order access
def test_customer_can_read_own_order(client, ayesha):
    response = client.get("/api/orders/ORD-1002", headers=ayesha)
    assert response.status_code == 200
    assert response.json()["status"] == "processing"


def test_order_lookup_requires_login(client):
    assert client.get("/api/orders/ORD-1002").status_code == 401


def test_other_customers_order_looks_exactly_like_missing_order(client, bilal, db):
    foreign = client.get("/api/orders/ORD-1002", headers=bilal)  # Ayesha's order
    missing = client.get("/api/orders/ORD-9999", headers=bilal)
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
    denied = db.query(AuditLog).filter_by(action="order_access_denied", target_id="ORD-1002").all()
    assert len(denied) == 1


def test_order_list_only_contains_own_orders(client, ayesha):
    numbers = {o["order_number"] for o in client.get("/api/orders", headers=ayesha).json()}
    assert numbers == {"ORD-1001", "ORD-1002", "ORD-1003"}


def test_chat_cannot_reveal_another_customers_order(client, bilal):
    result = chat(client, "Where is my order ORD-1002?", bilal)
    assert "couldn't find order ORD-1002" in result["reply"]
    assert result["cards"] == []


def test_chat_order_tracking_requires_sign_in(client):
    result = chat(client, "Where is my order ORD-1002?")
    assert result["cards"][0]["type"] == "login_required"
    assert "processing" not in result["reply"].lower()


# ---------------------------------------------------------------- cancellation: happy path
def _issue_token(client, headers, order_number="ORD-1002") -> str:
    body = client.post(f"/api/orders/{order_number}/cancellation-check", headers=headers).json()
    assert body["eligible"] is True, body
    return body["confirmation_token"]


def test_full_cancellation_flow_restocks_and_audits(client, ayesha, db):
    tent = db.query(Product).filter_by(sku="TNT-TL2").one()
    stock_before = db.get(Inventory, tent.id).quantity

    token = _issue_token(client, ayesha)
    response = client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha)
    assert response.status_code == 200
    assert response.json()["order"]["status"] == "cancelled"

    db.expire_all()
    assert db.query(Order).filter_by(order_number="ORD-1002").one().status == "cancelled"
    assert db.get(Inventory, tent.id).quantity == stock_before + 1
    actions = [a.action for a in db.query(AuditLog).filter_by(target_id="ORD-1002").order_by(AuditLog.id)]
    assert actions == ["cancellation_eligibility_checked", "cancellation_confirmation_issued", "order_cancelled"]


def test_chat_cancellation_returns_confirmation_card_but_does_not_cancel(client, ayesha, db):
    result = chat(client, "Please cancel my order ORD-1002", ayesha)
    card = result["cards"][0]
    assert card["type"] == "cancel_confirmation"
    assert len(card["confirmation_token"]) > 20
    db.expire_all()
    assert db.query(Order).filter_by(order_number="ORD-1002").one().status == "processing"


def test_token_is_not_saved_in_chat_history(client, ayesha, db):
    result = chat(client, "Cancel ORD-1002", ayesha)
    token = result["cards"][0]["confirmation_token"]
    stored = db.query(Message).filter_by(conversation_id=result["conversation_id"], role="assistant").one()
    assert token not in str(stored.meta)


def test_typing_yes_never_cancels(client, ayesha, db):
    first = chat(client, "Cancel ORD-1002", ayesha)
    second = chat(client, "yes", ayesha, conversation_id=first["conversation_id"])
    assert second["intent"] == "confirm_text"
    db.expire_all()
    assert db.query(Order).filter_by(order_number="ORD-1002").one().status == "processing"


def test_follow_up_cancel_it_uses_order_from_history(client, ayesha):
    first = chat(client, "Where is ORD-1002?", ayesha)
    second = chat(client, "ok, please cancel that order", ayesha, conversation_id=first["conversation_id"])
    assert second["intent"] == "cancel_order"
    assert second["cards"][0]["type"] == "cancel_confirmation"
    assert second["cards"][0]["order"]["order_number"] == "ORD-1002"


# ---------------------------------------------------------------- cancellation: refusals
def test_shipped_order_is_not_eligible_and_gets_no_token(client, ayesha):
    body = client.post("/api/orders/ORD-1003/cancellation-check", headers=ayesha).json()
    assert body["eligible"] is False
    assert body["code"] == "already_shipped"
    assert body["confirmation_token"] is None


def test_delivered_and_already_cancelled_orders_are_not_eligible(client, bilal):
    assert client.post("/api/orders/ORD-1006/cancellation-check", headers=bilal).json()["code"] == "already_delivered"
    assert client.post("/api/orders/ORD-1005/cancellation-check", headers=bilal).json()["code"] == "already_cancelled"


def test_token_cannot_be_reused(client, ayesha):
    token = _issue_token(client, ayesha)
    assert client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha).status_code == 200
    again = client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha)
    assert again.status_code == 409


def test_made_up_token_is_rejected_and_audited(client, ayesha, db):
    response = client.post("/api/orders/ORD-1002/cancel",
                           json={"confirmation_token": "the-model-says-the-user-confirmed"}, headers=ayesha)
    assert response.status_code == 400
    assert db.query(AuditLog).filter_by(action="order_cancel_rejected", reason="invalid_token").count() == 1


def test_token_from_one_order_cannot_cancel_another(client, ayesha, bilal):
    token = _issue_token(client, ayesha, "ORD-1002")
    # Bilal cannot use Ayesha's token on Ayesha's order (ownership check -> 404) ...
    assert client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=bilal).status_code == 404
    # ... nor on his own order (token bound to a different order/customer -> 400).
    assert client.post("/api/orders/ORD-1004/cancel", json={"confirmation_token": token}, headers=bilal).status_code == 400


def test_expired_token_is_rejected(client, ayesha, db):
    token = _issue_token(client, ayesha)
    request = db.query(CancellationRequest).filter_by(used_at=None).one()
    request.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    response = client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha)
    assert response.status_code == 410


def test_eligibility_is_rechecked_before_cancelling(client, ayesha, db):
    token = _issue_token(client, ayesha)
    order = db.query(Order).filter_by(order_number="ORD-1002").one()
    order.status = "shipped"  # the warehouse ships it while the customer is deciding
    db.commit()
    response = client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha)
    assert response.status_code == 409
    db.expire_all()
    assert db.query(Order).filter_by(order_number="ORD-1002").one().status == "shipped"


def test_new_request_supersedes_old_token(client, ayesha):
    old = _issue_token(client, ayesha)
    new = _issue_token(client, ayesha)
    assert client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": old}, headers=ayesha).status_code == 409
    assert client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": new}, headers=ayesha).status_code == 200


def test_declining_keeps_the_order_and_burns_the_token(client, ayesha, db):
    token = _issue_token(client, ayesha)
    declined = client.post("/api/orders/ORD-1002/cancel/decline", json={"confirmation_token": token}, headers=ayesha)
    assert declined.status_code == 200
    assert client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha).status_code == 409
    db.expire_all()
    assert db.query(Order).filter_by(order_number="ORD-1002").one().status == "processing"
    assert db.query(AuditLog).filter_by(action="cancellation_declined").count() == 1


def test_cancel_endpoint_requires_login(client):
    response = client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": "x" * 20})
    assert response.status_code == 401
