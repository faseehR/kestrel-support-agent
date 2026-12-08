"""Hybrid retrieval: Qdrant vector search + BM25 keyword search, fused with Reciprocal Rank Fusion.

Why hybrid?
  * Vector search finds passages with similar *meaning* ("parcel" ~ "delivery").
  * BM25 finds exact *terms* (product names, "ORD", "JazzCash") that embeddings can blur.
  * RRF merges the two ranked lists without needing their scores on the same scale:
        rrf_score(doc) = sum over lists of 1 / (k + rank_in_that_list)
"""
import uuid
from dataclasses import dataclass, field

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from rank_bm25 import BM25Okapi

from app.rag.embeddings import Embedder
from app.rag.loader import Chunk
from app.rag.text import tokenize


@dataclass
class RetrievedChunk:
    chunk: Chunk
    score: float  # the fused score for hybrid, else the native score
    vector_score: float | None = None
    bm25_score: float | None = None
    ranks: dict[str, int] = field(default_factory=dict)

    def to_source(self, number: int) -> dict:
        snippet = self.chunk.text if len(self.chunk.text) <= 280 else self.chunk.text[:277].rsplit(" ", 1)[0] + "…"
        return {
            "number": number,
            "chunk_id": self.chunk.id,
            "doc_id": self.chunk.doc_id,
            "title": self.chunk.title,
            "section": self.chunk.section,
            "category": self.chunk.category,
            "snippet": snippet,
        }


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return scores


class HybridRetriever:
    def __init__(self, embedder: Embedder, qdrant: QdrantClient, collection: str, rrf_k: int = 60):
        self.embedder = embedder
        self.qdrant = qdrant
        self.collection = collection
        self.rrf_k = rrf_k
        self.chunks: dict[str, Chunk] = {}
        self._order: list[str] = []
        self._bm25: BM25Okapi | None = None

    # ---------- indexing ----------
    def index(self, chunks: list[Chunk]) -> int:
        if not chunks:
            raise ValueError("No chunks to index")
        self.chunks = {c.id: c for c in chunks}
        self._order = [c.id for c in chunks]
        self._bm25 = BM25Okapi([tokenize(c.search_text) for c in chunks])

        vectors = self.embedder.embed([c.search_text for c in chunks])
        if self.qdrant.collection_exists(self.collection):
            self.qdrant.delete_collection(self.collection)
        self.qdrant.create_collection(
            self.collection, vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE)
        )
        self.qdrant.upsert(
            self.collection,
            points=[
                PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, c.id)), vector=v, payload=c.to_dict())
                for c, v in zip(chunks, vectors)
            ],
            wait=True,
        )
        return len(chunks)

    @property
    def size(self) -> int:
        return len(self.chunks)

    # ---------- searching ----------
    def vector_search(self, query: str, limit: int) -> list[tuple[str, float]]:
        vector = self.embedder.embed([query])[0]
        result = self.qdrant.query_points(self.collection, query=vector, limit=limit, with_payload=["id"])
        return [(point.payload["id"], float(point.score)) for point in result.points]

    def bm25_search(self, query: str, limit: int) -> list[tuple[str, float]]:
        if self._bm25 is None:
            return []
        tokens = tokenize(query)
        if not tokens:
            return []
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(zip(self._order, scores), key=lambda pair: pair[1], reverse=True)
        return [(chunk_id, float(score)) for chunk_id, score in ranked[:limit] if score > 0]

    def search(self, query: str, k: int = 4, mode: str = "hybrid", candidates: int = 20) -> list[RetrievedChunk]:
        if mode == "vector":
            return [RetrievedChunk(self.chunks[cid], s, vector_score=s) for cid, s in self.vector_search(query, k)]
        if mode == "bm25":
            return [RetrievedChunk(self.chunks[cid], s, bm25_score=s) for cid, s in self.bm25_search(query, k)]
        if mode != "hybrid":
            raise ValueError(f"Unknown retrieval mode: {mode}")

        vector_hits = self.vector_search(query, candidates)
        bm25_hits = self.bm25_search(query, candidates)
        fused = reciprocal_rank_fusion([[c for c, _ in vector_hits], [c for c, _ in bm25_hits]], k=self.rrf_k)
        vector_scores, bm25_scores = dict(vector_hits), dict(bm25_hits)
        vector_ranks = {c: i for i, (c, _) in enumerate(vector_hits, start=1)}
        bm25_ranks = {c: i for i, (c, _) in enumerate(bm25_hits, start=1)}
        best = sorted(fused.items(), key=lambda pair: pair[1], reverse=True)[:k]
        return [
            RetrievedChunk(
                self.chunks[cid], score,
                vector_score=vector_scores.get(cid), bm25_score=bm25_scores.get(cid),
                ranks={k_: v for k_, v in (("vector", vector_ranks.get(cid)), ("bm25", bm25_ranks.get(cid))) if v},
            )
            for cid, score in best
        ]
