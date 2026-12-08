"""Shared pytest fixtures.

By default tests use a throwaway SQLite file so they run anywhere with no setup.
To run the same tests against PostgreSQL (recommended before deploying):
    TEST_DATABASE_URL=postgresql://support:support@localhost:5432/support_test pytest
"""
import os
import tempfile
from pathlib import Path

# Environment must be configured BEFORE the app modules are imported.
_tmp = Path(tempfile.mkdtemp(prefix="kestrel-tests-"))
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp / 'test.db'}")
os.environ["ENVIRONMENT"] = "test"
os.environ["LLM_API_KEY"] = ""  # tests never call a real LLM; fakes are injected where needed
os.environ["EMBEDDING_PROVIDER"] = "local"
os.environ["QDRANT_URL"] = ""
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["DEMO_MODE"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import limiter  # noqa: E402
from app.seed import reset_and_seed  # noqa: E402

AYESHA = ("ayesha@demo.kestrel.pk", "Demo@1234")  # owns ORD-1001 (delivered), 1002 (processing), 1003 (shipped)
BILAL = ("bilal@demo.kestrel.pk", "Demo@1234")  # owns ORD-1004 (pending), 1005 (cancelled), 1006 (delivered)
ADMIN = ("admin@demo.kestrel.pk", "Admin@1234")


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:  # runs the lifespan: create tables, seed, build RAG index
        yield test_client


@pytest.fixture(autouse=True)
def fresh_data(client):
    """Every test starts from the same synthetic data."""
    reset_and_seed()
    limiter.reset()
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


def login(client: TestClient, account: tuple[str, str]) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": account[0], "password": account[1]})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def ayesha(client):
    return login(client, AYESHA)


@pytest.fixture
def bilal(client):
    return login(client, BILAL)


@pytest.fixture
def admin(client):
    return login(client, ADMIN)


def chat(client: TestClient, message: str, headers: dict | None = None, conversation_id: str | None = None) -> dict:
    body = {"message": message}
    if conversation_id:
        body["conversation_id"] = conversation_id
    response = client.post("/api/chat", json=body, headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


class FakeLLM:
    """Deterministic stand-in for a real model. `replies` are returned in order; an Exception is raised."""

    name = "fake"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, system, messages, json_mode=False, max_tokens=500):
        self.calls.append({"system": system, "messages": messages, "json_mode": json_mode})
        reply = self.replies.pop(0) if self.replies else "INSUFFICIENT_EVIDENCE"
        if isinstance(reply, Exception):
            raise reply
        return reply
