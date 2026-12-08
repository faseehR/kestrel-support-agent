# LinkedIn post draft

Edit freely — add your demo link and a short screen recording before posting.

---

I built an AI customer-support agent that's allowed to cancel orders — and the interesting part is how hard I made
that.

The project: a support assistant for a (fictional) trekking-gear store in Lahore. It answers policy questions from
the store's documents with sources, checks live stock and prices, tracks orders, cancels unshipped orders, and opens a
ticket for a human when it can't help.

A few design decisions I'd defend in any interview:

🔹 The LLM never touches the database. It can pick a route and phrase an answer. Stock, prices and orders come from
PostgreSQL through small, validated Python functions.

🔹 "Yes, cancel it" in the chat does nothing. Cancelling needs a single-use, expiring token that only the server can
issue, bound to one order and one customer. The server re-checks eligibility before changing anything, and every
step lands in an audit log.

🔹 Asking for someone else's order returns exactly the same response as a non-existent order — no hints.

🔹 When the documents don't contain the answer, it says so and offers a human instead of guessing.

🔹 Retrieval is hybrid: vector search (Qdrant) + BM25 merged with Reciprocal Rank Fusion. On my 46-question eval set,
hybrid improved Recall@1 from 0.82 to 0.87 over either method alone. Small set, honest numbers — the write-up lists
where it still fails.

Stack: Python, FastAPI, LangGraph, Qdrant, BM25, PostgreSQL, Next.js, pytest (76 tests), Docker.

Demo: <link>   Code: <GitHub link>

If you run a store that answers the same customer questions every day, I'd be glad to talk about adapting it.

#AIEngineering #LLM #RAG #LangGraph #FastAPI #Python
