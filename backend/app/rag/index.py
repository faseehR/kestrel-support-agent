"""Builds and holds the single knowledge index used by the app (created once at startup)."""
import logging
import threading

from qdrant_client import QdrantClient

from app.config import Settings, get_settings
from app.rag.embeddings import LocalHashEmbedder, build_embedder
from app.rag.loader import load_knowledge_base
from app.rag.retriever import HybridRetriever

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_index: HybridRetriever | None = None
_status: dict = {"ready": False, "embedder": None, "chunks": 0, "vector_store": None, "warning": None}


def _qdrant_client(settings: Settings) -> tuple[QdrantClient, str]:
    if settings.qdrant_url:
        return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None, timeout=20), "qdrant-server"
    return QdrantClient(location=":memory:"), "qdrant-in-memory"


def build_index(settings: Settings | None = None) -> HybridRetriever:
    """(Re)build the index from the knowledge-base folder. Safe to call again after editing documents."""
    global _index
    settings = settings or get_settings()
    with _lock:
        warning = None
        try:
            embedder = build_embedder(settings)
        except Exception as exc:  # e.g. bad API key: keep the demo alive, but say so loudly
            logger.exception("Embedding provider failed; falling back to local hashing embeddings")
            embedder = LocalHashEmbedder()
            warning = f"Embedding provider failed ({type(exc).__name__}); using local fallback"
        qdrant, store_name = _qdrant_client(settings)
        retriever = HybridRetriever(embedder, qdrant, settings.qdrant_collection, rrf_k=settings.rrf_k)
        count = retriever.index(load_knowledge_base(settings.knowledge_base_dir))
        _index = retriever
        _status.update(ready=True, embedder=embedder.name, chunks=count, vector_store=store_name, warning=warning)
        logger.info("Knowledge index ready: %s chunks, embedder=%s, store=%s", count, embedder.name, store_name)
        return retriever


def get_index() -> HybridRetriever:
    return _index if _index is not None else build_index()


def index_status() -> dict:
    return dict(_status)
