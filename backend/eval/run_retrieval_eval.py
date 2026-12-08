"""Retrieval + abstention evaluation.  Run from backend/:  python -m eval.run_retrieval_eval

Compares vector-only, BM25-only and hybrid (RRF) retrieval on eval/retrieval_eval_set.json and
writes eval/results/retrieval_results.{json,md}. Uses whatever EMBEDDING_PROVIDER is configured,
so you can re-run it after switching to real embeddings and compare honestly.

Metrics (computed over answerable questions only):
  Recall@K     – share of questions with at least one relevant chunk in the top K   ("hit rate")
  Precision@K  – relevant chunks in top K / K, averaged over questions
  MRR          – mean of 1/rank of the first relevant chunk (0 if none in the top 10)
Abstention (evidence gate, hybrid mode):
  answered_correctly  – answerable questions that pass the gate
  abstained_correctly – unanswerable questions that are blocked by the gate
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings
from app.rag.evidence import check_evidence
from app.rag.index import build_index

HERE = Path(__file__).parent
KS = (1, 3, 5)


def label(chunk) -> str:
    return f"{chunk.doc_id}#{chunk.section}"


def evaluate() -> dict:
    settings = get_settings()
    retriever = build_index(settings)
    questions = json.loads((HERE / "retrieval_eval_set.json").read_text())["questions"]
    answerable = [q for q in questions if q["relevant"]]
    unanswerable = [q for q in questions if not q["relevant"]]

    results: dict = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "embedder": retriever.embedder.name,
        "chunks_indexed": retriever.size,
        "questions_answerable": len(answerable),
        "questions_unanswerable": len(unanswerable),
        "modes": {},
        "failures": {},
    }
    for mode in ("vector", "bm25", "hybrid"):
        recall = {k: 0.0 for k in KS}
        precision = {k: 0.0 for k in KS}
        reciprocal_ranks = []
        failures = []
        for item in answerable:
            ranked = [label(r.chunk) for r in retriever.search(item["q"], k=10, mode=mode)]
            relevant = set(item["relevant"])
            for k in KS:
                top = ranked[:k]
                recall[k] += 1.0 if relevant & set(top) else 0.0
                precision[k] += len([x for x in top if x in relevant]) / k
            first = next((i for i, x in enumerate(ranked, start=1) if x in relevant), None)
            reciprocal_ranks.append(1.0 / first if first else 0.0)
            if first != 1:
                failures.append({"q": item["q"], "expected": item["relevant"], "got_top1": ranked[0] if ranked else None,
                                 "first_relevant_rank": first})
        n = len(answerable)
        results["modes"][mode] = {
            **{f"recall@{k}": round(recall[k] / n, 3) for k in KS},
            **{f"precision@{k}": round(precision[k] / n, 3) for k in KS},
            "mrr": round(sum(reciprocal_ranks) / n, 3),
        }
        results["failures"][mode] = failures

    # Evidence gate (what the agent actually uses), on the configured mode and top-k.
    def passes(q: str) -> bool:
        hits = retriever.search(q, k=settings.retrieval_top_k, mode=settings.retrieval_mode)
        return check_evidence(q, hits, retriever.embedder.name, settings.evidence_min_vector_score).sufficient

    answered = [q["q"] for q in answerable if passes(q["q"])]
    blocked = [q["q"] for q in unanswerable if not passes(q["q"])]
    results["abstention"] = {
        "mode": settings.retrieval_mode,
        "answerable_passed_gate": f"{len(answered)}/{len(answerable)}",
        "unanswerable_blocked": f"{len(blocked)}/{len(unanswerable)}",
        "wrongly_blocked": [q["q"] for q in answerable if q["q"] not in answered],
        "wrongly_answered": [q["q"] for q in unanswerable if q["q"] not in blocked],
    }
    return results


def to_markdown(r: dict) -> str:
    lines = [
        "# Retrieval evaluation results",
        "",
        f"- Run at: {r['run_at']}",
        f"- Embedder: `{r['embedder']}`  |  Chunks indexed: {r['chunks_indexed']}",
        f"- Questions: {r['questions_answerable']} answerable, {r['questions_unanswerable']} unanswerable",
        "",
        "| Mode | Recall@1 | Recall@3 | Recall@5 | Precision@1 | Precision@3 | MRR |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode, m in r["modes"].items():
        lines.append(f"| {mode} | {m['recall@1']} | {m['recall@3']} | {m['recall@5']} | {m['precision@1']} | "
                     f"{m['precision@3']} | {m['mrr']} |")
    a = r["abstention"]
    lines += [
        "",
        f"## Evidence gate ({a['mode']})",
        f"- Answerable questions that passed: **{a['answerable_passed_gate']}**",
        f"- Unanswerable questions correctly blocked: **{a['unanswerable_blocked']}**",
        f"- Wrongly blocked: {a['wrongly_blocked'] or 'none'}",
        f"- Wrongly answered: {a['wrongly_answered'] or 'none'}",
        "",
        "## Questions where the first result was not relevant (hybrid)",
    ]
    for f in r["failures"]["hybrid"] or []:
        lines.append(f"- \"{f['q']}\" → top-1 `{f['got_top1']}`; first relevant at rank {f['first_relevant_rank']}")
    if not r["failures"]["hybrid"]:
        lines.append("- none")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = evaluate()
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "retrieval_results.json").write_text(json.dumps(report, indent=2))
    (out / "retrieval_results.md").write_text(to_markdown(report))
    print(to_markdown(report))
