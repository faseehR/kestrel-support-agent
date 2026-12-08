"""FastAPI application entry point.  Run locally with:  uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import admin, auth, chat, store
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.rag.index import build_index, index_status
from app.seed import DEMO_ACCOUNTS, seed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    Base.metadata.create_all(engine)  # simple schema management for the MVP (Alembic is the next step)
    if settings.seed_demo_data:
        with SessionLocal() as db:
            if seed(db):
                logger.info("Seeded synthetic demo data")
    build_index(settings)
    yield


settings = get_settings()
app = FastAPI(
    title="Kestrel Outdoor — AI Support Agent API",
    description="FastAPI + LangGraph + hybrid RAG (Qdrant + BM25) customer-support agent. Demo data is synthetic.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,  # we use Authorization headers, not cookies
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(store.router)
app.include_router(admin.router)


@app.exception_handler(Exception)
async def unhandled_error(request, exc):  # never return stack traces to clients
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    database = "ok"
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        database = "unavailable"
    rag = index_status()
    return {
        "status": "ok" if database == "ok" and rag["ready"] else "degraded",
        "database": database,
        "knowledge_index": {"ready": rag["ready"], "chunks": rag["chunks"], "embedder": rag["embedder"],
                            "vector_store": rag["vector_store"]},
        "llm": "configured" if get_settings().llm_enabled else "offline-mode",
    }


@app.get("/api/meta", tags=["meta"])
def meta() -> dict:
    """Public info for the frontend. Demo credentials are shown only when DEMO_MODE=true."""
    s = get_settings()
    return {
        "store_name": "Kestrel Outdoor Co.",
        "demo_mode": s.demo_mode,
        "llm_mode": "llm" if s.llm_enabled else "offline",
        "demo_accounts": [
            {"email": a["email"], "password": a["password"], "full_name": a["full_name"], "role": a["role"]}
            for a in DEMO_ACCOUNTS
        ] if s.demo_mode else [],
    }
