# Evaluation

All numbers below come from actually running the code on 2 November 2026. Re-run them yourself:
```bash
cd backend
python -m eval.run_retrieval_eval     # writes eval/results/retrieval_results.{md,json}
pytest                                # behaviour, security and failure tests
```

## Retrieval

**Dataset:** `backend/eval/retrieval_eval_set.json` — 46 hand-written questions over the synthetic knowledge base
(37 chunks): 38 answerable, each labelled with the chunk(s) that answer it, and 8 unanswerable ones.
Many questions are paraphrases rather than copies of headings ("When will my parcel arrive if I live in Gilgit?").

**Configuration:** `EMBEDDING_PROVIDER=local` (hashing embeddings, 1024 dims), Qdrant in-memory, BM25Okapi,
RRF k=60, top-k 4 for the gate.

| Mode | Recall@1 | Recall@3 | Recall@5 | Precision@1 | Precision@3 | MRR |
|---|---|---|---|---|---|---|
| Vector (local hashing) | 0.816 | 0.974 | 0.974 | 0.816 | 0.333 | 0.877 |
| BM25 | 0.816 | 0.974 | 1.000 | 0.816 | 0.333 | 0.884 |
| **Hybrid (RRF)** | **0.868** | 0.974 | 1.000 | **0.868** | 0.333 | **0.914** |

Precision@3 is capped near 0.33 because most questions have exactly one relevant chunk.

**Evidence gate (hybrid):** 34/38 answerable questions passed; 7/8 unanswerable questions were correctly blocked.
- Wrongly blocked (agent says "can't verify" although the answer exists): the Gilgit delivery question,
  "What happens if the courier can't reach me?", the jacket size exchange, "Can I pay with JazzCash?"
- Wrongly answered: "What is your Instagram account?" (the word "account" matches the FAQ about accounts).

### Honest reading of these results
- Hybrid beats either method alone on Recall@1 and MRR, which is the argument for RRF.
- The "vector" baseline here uses **lexical** hashing embeddings, so it behaves much like BM25. Real semantic
  embeddings should mainly fix paraphrase failures (e.g. "courier can't reach me" vs "failed delivery attempts").
  This has **not** been measured yet — it needs an API key. Run the script with `EMBEDDING_PROVIDER=openai`
  and add the row.
- The evidence thresholds were set by hand while building, and are evaluated on this same small set, so the gate
  numbers are optimistic. A real client deployment needs a held-out set built from their actual support inbox.
- Reranking (step 4 in the brief) is not implemented: with Recall@5 already at 1.0 on this set there was no
  measured problem for it to solve. Add it if a larger set shows good chunks ranked 3–5.

## Answer faithfulness and relevance
Not measured numerically yet. What exists:
- Offline mode answers are **extractive** (copied sentences), so they are faithful to the source by construction.
- LLM mode is constrained by the prompt to cite `[n]`; only cited sources are shown, and the literal
  `INSUFFICIENT_EVIDENCE` reply triggers abstention (tested with a fake model).
- Next step: an LLM-as-judge script (or RAGAS) that scores each answer against its retrieved chunks.

## Agent and security behaviour (pytest)
76 tests, all passing on both SQLite and PostgreSQL 16. Coverage by area:

| Area | Examples |
|---|---|
| Routing | 15 labelled messages through the rule classifier; LLM JSON output parsed; bad JSON, unknown intent and provider errors fall back to rules; the model cannot produce "confirm" or choose the order number |
| Products | exists / doesn't exist; in stock / out of stock; stock change in admin is reflected in the next answer; SQL-looking input is treated as text |
| Orders | own order; another customer's order looks identical to a missing one and is audit-logged; login required |
| Cancellation | eligible flow restocks and audits; shipped/delivered/cancelled refused; typed "yes" ignored; token reuse 409; made-up token 400; token for another order 400; expired 410; re-check after the order ships 409; decline burns the token; newer request supersedes older token; token not stored in chat history |
| Escalation | human request creates a ticket containing the earlier issue; tool failure creates a ticket; ticket-creation failure is not reported as success |
| Failures | LLM outage → extractive answer; database error in a tool → honest message + ticket |
| Admin | customers get 403, guests 401; inventory validation and audit; ticket status validation; demo reset |

One real bug was found only by running the suite on PostgreSQL: the demo-reset endpoint deadlocked because its
own request session held a lock on `users` while `DROP TABLE` waited for it. SQLite didn't show it. Fixed in
`api/admin.py`.
