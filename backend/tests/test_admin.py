"""Admin endpoints are protected and audited."""
from app.models import AuditLog
from tests.conftest import chat


def test_customers_cannot_use_admin_endpoints(client, ayesha):
    for path in ("/api/admin/metrics", "/api/admin/orders", "/api/admin/audit-logs", "/api/admin/tickets"):
        assert client.get(path, headers=ayesha).status_code == 403
        assert client.get(path).status_code == 401


def test_admin_metrics_count_activity(client, admin):
    chat(client, "I want to talk to a human")
    body = client.get("/api/admin/metrics", headers=admin).json()
    assert body["tickets_total"] == 1
    assert body["escalations_by_reason"] == {"customer_requested": 1}
    assert body["intents"]["human_support"] == 1
    assert body["products_out_of_stock"] == 2


def test_inventory_update_is_validated_and_audited(client, admin, db):
    assert client.patch("/api/admin/products/1/inventory", json={"quantity": -3}, headers=admin).status_code == 422
    response = client.patch("/api/admin/products/1/inventory", json={"quantity": 7}, headers=admin)
    assert response.json()["stock_quantity"] == 7
    entry = db.query(AuditLog).filter_by(action="inventory_updated").one()
    assert entry.details["to"] == 7 and entry.actor_type == "admin"


def test_admin_can_update_ticket_status(client, admin):
    ticket = client.post("/api/support-tickets", json={"issue": "Need help with sizing"}).json()
    response = client.patch(f"/api/admin/tickets/{ticket['id']}", json={"status": "resolved"}, headers=admin)
    assert response.json()["status"] == "resolved"
    bad = client.patch(f"/api/admin/tickets/{ticket['id']}", json={"status": "deleted"}, headers=admin)
    assert bad.status_code == 422


def test_admin_sees_conversations_with_trace(client, admin):
    convo = chat(client, "What is your return policy?")["conversation_id"]
    listed = client.get("/api/admin/conversations", headers=admin).json()
    assert listed[0]["id"] == convo
    messages = client.get(f"/api/admin/conversations/{convo}", headers=admin).json()
    assert messages[1]["meta"]["trace"][0] == "validate_input"


def test_reset_demo_restores_data(client, admin, ayesha):
    token = client.post("/api/orders/ORD-1002/cancellation-check", headers=ayesha).json()["confirmation_token"]
    client.post("/api/orders/ORD-1002/cancel", json={"confirmation_token": token}, headers=ayesha)
    assert client.post("/api/admin/reset-demo", headers=admin).status_code == 200
    from tests.conftest import AYESHA, login

    fresh = login(client, AYESHA)
    assert client.get("/api/orders/ORD-1002", headers=fresh).json()["status"] == "processing"
