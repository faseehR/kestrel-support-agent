"""Health, auth and product endpoints."""
from tests.conftest import AYESHA


def test_health_reports_database_and_index(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["knowledge_index"]["ready"] is True
    assert body["knowledge_index"]["chunks"] > 10
    assert body["llm"] == "offline-mode"


def test_meta_lists_demo_accounts(client):
    body = client.get("/api/meta").json()
    assert body["demo_mode"] is True
    assert {a["role"] for a in body["demo_accounts"]} == {"customer", "admin"}


# ---------------------------------------------------------------- auth
def test_login_success_returns_token_and_user(client):
    response = client.post("/api/auth/login", json={"email": AYESHA[0], "password": AYESHA[1]})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "customer"


def test_login_is_case_insensitive_for_email(client):
    response = client.post("/api/auth/login", json={"email": AYESHA[0].upper(), "password": AYESHA[1]})
    assert response.status_code == 200


def test_login_wrong_password_and_unknown_user_give_same_error(client):
    wrong = client.post("/api/auth/login", json={"email": AYESHA[0], "password": "nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_register_creates_customer_never_admin(client):
    response = client.post("/api/auth/register",
                           json={"email": "new@example.com", "full_name": "New Person", "password": "longenough1"})
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "customer"


def test_register_duplicate_email_conflicts(client):
    response = client.post("/api/auth/register",
                           json={"email": AYESHA[0], "full_name": "Someone", "password": "longenough1"})
    assert response.status_code == 409


def test_register_validates_input(client):
    assert client.post("/api/auth/register", json={"email": "not-an-email", "full_name": "Ab",
                                                    "password": "longenough1"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "a@example.com", "full_name": "Ab",
                                                    "password": "short"}).status_code == 422


def test_me_requires_valid_token(client, ayesha):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/auth/me", headers=ayesha).json()["email"] == AYESHA[0]


def test_passwords_are_hashed(db):
    from app.models import User

    user = db.query(User).filter_by(email=AYESHA[0]).one()
    assert user.password_hash != AYESHA[1]
    assert user.password_hash.startswith("$2")  # bcrypt


# ---------------------------------------------------------------- products
def test_product_search_returns_live_stock(client):
    results = client.get("/api/products", params={"q": "TrailLite tent"}).json()
    assert results[0]["name"] == "TrailLite 2 Tent"
    assert results[0]["stock_status"] == "in_stock"
    assert len(results) == 1  # the other tent is a weaker match and is filtered out


def test_out_of_stock_product_is_reported(client):
    results = client.get("/api/products", params={"q": "Summit Pro"}).json()
    assert results[0]["stock_quantity"] == 0
    assert results[0]["stock_status"] == "out_of_stock"


def test_product_search_treats_sql_as_plain_text(client):
    response = client.get("/api/products", params={"q": "%' OR 1=1 --"})
    assert response.status_code == 200
    assert response.json() == []


def test_unknown_product_returns_404(client):
    assert client.get("/api/products/99999").status_code == 404


def test_rate_limit_blocks_excess_requests():
    from app.rate_limit import RateLimiter

    limiter = RateLimiter(limit=3)
    assert [limiter.allow("ip") for _ in range(4)] == [True, True, True, False]
    assert limiter.allow("other-ip") is True
