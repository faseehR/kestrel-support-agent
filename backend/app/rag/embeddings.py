"""Embedding providers: turn text into vectors.

* OpenAIEmbedder   – real semantic embeddings from any OpenAI-compatible embeddings API.
* LocalHashEmbedder – a free, offline fallback using the "hashing trick" on words + word pairs.
  It captures *lexical* similarity only (shared words), not meaning. It exists so the project
  runs and can be tested without an API key. Use real embeddings for a client deployment.
"""
import hashlib
import math
from typing import Protocol

import numpy as np

from app.config import Settings
from app.rag.text import tokenize


class Embedder(Protocol):
    name: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LocalHashEmbedder:
    name = "local-hash"

    def __init__(self, dimension: int = 1024):
        self.dimension = dimension

    def _index(self, feature: str) -> tuple[int, float]:
        digest = hashlib.md5(feature.encode()).digest()
        index = int.from_bytes(digest[:4], "little") % self.dimension
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        return index, sign

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = np.zeros(self.dimension, dtype=np.float32)
            tokens = tokenize(text)
            features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
            counts: dict[str, int] = {}
            for feature in features:
                counts[feature] = counts.get(feature, 0) + 1
            for feature, count in counts.items():
                index, sign = self._index(feature)
                vector[index] += sign * (1.0 + math.log(count))
            norm = float(np.linalg.norm(vector))
            vectors.append((vector / norm).tolist() if norm > 0 else vector.tolist())
        return vectors


class OpenAIEmbedder:
    def __init__(self, api_key: str, model: str, base_url: str | None = None, timeout: float = 25.0):
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=timeout)
        self.model = model
        self.name = f"openai:{model}"
        self.dimension = len(self.embed(["dimension probe"])[0])

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 64):  # batch to stay under request limits
            response = self._client.embeddings.create(model=self.model, input=texts[start:start + 64])
            vectors.extend(item.embedding for item in response.data)
        return vectors


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_provider == "openai":
        api_key = settings.embedding_api_key or settings.llm_api_key
        if not api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=openai needs EMBEDDING_API_KEY or LLM_API_KEY")
        return OpenAIEmbedder(
            api_key=api_key,
            model=settings.embedding_model,
            base_url=settings.embedding_base_url or settings.llm_base_url or None,
            timeout=settings.llm_timeout_seconds,
        )
    return LocalHashEmbedder()
