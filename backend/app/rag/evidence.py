"""Evidence check: is what we retrieved actually good enough to answer from?

Retrieval *always* returns something (the "least bad" chunks), even for "Do you sell kayaks?".
Without this gate the assistant would answer confidently from unrelated text. We combine:
  * coverage – what fraction of the question's content words appear in the chunk
  * vector similarity – cosine score from Qdrant
Thresholds differ by embedder because local hashing scores and semantic scores use different scales.
They were tuned on eval/retrieval_eval_set.json (see docs/EVALUATION.md); re-tune for real data.
"""
from dataclasses import dataclass

from app.rag.retriever import RetrievedChunk
from app.rag.text import tokenize


@dataclass(frozen=True)
class EvidenceDecision:
    sufficient: bool
    reason: str
    best_coverage: float
    best_vector_score: float


def coverage(query: str, text: str) -> float:
    query_terms = set(tokenize(query))
    if not query_terms:
        return 0.0
    return len(query_terms & set(tokenize(text))) / len(query_terms)


def check_evidence(
    query: str, results: list[RetrievedChunk], embedder_name: str, min_vector_score: float | None = None
) -> EvidenceDecision:
    if not results or not tokenize(query):
        return EvidenceDecision(False, "no_results", 0.0, 0.0)

    best_cov = max(coverage(query, r.chunk.search_text) for r in results)
    best_vec = max((r.vector_score or 0.0) for r in results)

    if embedder_name.startswith("local"):
        threshold = 0.10 if min_vector_score is None else min_vector_score
        sufficient = best_cov >= 0.5 and best_vec >= threshold
    else:  # semantic embeddings: allow paraphrases with little word overlap
        threshold = 0.30 if min_vector_score is None else min_vector_score
        sufficient = best_vec >= threshold + 0.2 or (best_vec >= threshold and best_cov >= 0.34)

    return EvidenceDecision(sufficient, "ok" if sufficient else "low_relevance", round(best_cov, 3), round(best_vec, 3))
