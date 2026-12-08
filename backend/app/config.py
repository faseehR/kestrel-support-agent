"""Application settings, loaded from environment variables (and an optional .env file).

Every secret (database password, JWT secret, LLM API key) comes from the environment.
Nothing secret is hard-coded; the defaults below are safe *local development* values only.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-change-me-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- General ---
    app_name: str = "Kestrel Outdoor AI Support Agent"
    environment: str = "development"  # development | test | production
    demo_mode: bool = True  # shows demo credentials in /api/meta and allows demo reset

    # --- Database ---
    database_url: str = "postgresql+psycopg://support:support@localhost:5432/support_agent"
    seed_demo_data: bool = True  # seed synthetic data on startup when the DB is empty

    # --- Auth ---
    jwt_secret: str = INSECURE_DEFAULT_SECRET
    jwt_expire_minutes: int = 720
    bcrypt_rounds: int = 12  # lowered only in tests to keep them fast

    # --- HTTP ---
    cors_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = 30  # per client IP, applied to chat + login

    # --- LLM (any OpenAI-compatible API: OpenAI, Groq, Gemini, OpenRouter, ...) ---
    llm_api_key: str = ""  # empty => offline mode (rule-based routing + extractive answers)
    llm_base_url: str = ""  # empty => official OpenAI endpoint
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 25.0

    # --- Embeddings ---
    embedding_provider: str = "local"  # local | openai
    embedding_api_key: str = ""  # falls back to llm_api_key
    embedding_base_url: str = ""  # falls back to llm_base_url
    embedding_model: str = "text-embedding-3-small"

    # --- Vector database (Qdrant) ---
    qdrant_url: str = ""  # empty => embedded in-memory Qdrant (rebuilt at startup)
    qdrant_api_key: str = ""
    qdrant_collection: str = "kestrel_knowledge_base"

    # --- Retrieval ---
    knowledge_base_dir: str = str(BACKEND_DIR / "knowledge_base")
    retrieval_mode: str = "hybrid"  # vector | bm25 | hybrid
    retrieval_top_k: int = 4
    rrf_k: int = 60
    # Minimum cosine similarity for the vector side to count as evidence.
    # Local hashing embeddings and real semantic embeddings live on different scales,
    # so leave this empty to use the per-provider default (see rag/evidence.py).
    evidence_min_vector_score: float | None = None

    # --- Business rules ---
    cancellation_token_ttl_minutes: int = 10

    @field_validator("database_url")
    @classmethod
    def normalise_database_url(cls, value: str) -> str:
        # Hosting providers (Render, Neon, Railway) often hand out postgres:// URLs.
        # SQLAlchemy needs the driver name, and we use psycopg (v3).
        if value.startswith("postgres://"):
            value = "postgresql://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.environment == "production" and settings.jwt_secret == INSECURE_DEFAULT_SECRET:
        raise RuntimeError("JWT_SECRET must be set to a strong random value in production.")
    return settings
