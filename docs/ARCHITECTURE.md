# Architecture

## System overview

```mermaid
flowchart LR
  U[Customer / Admin<br>browser] -->|HTTPS + JWT| FE[Next.js frontend]
  FE -->|REST JSON| API[FastAPI backend]
  API --> G[LangGraph agent]
  G -->|search| R[Hybrid retriever]
  R --> Q[(Qdrant<br>vectors)]
  R --> B[BM25 index<br>in memory]
  G -->|narrow tool functions| S[Services:<br>products, orders,<br>cancellation, tickets]
  S --> PG[(PostgreSQL)]
  G -.->|optional| LLM[LLM provider<br>OpenAI-compatible]
  API -->|Confirm button only| C[Cancellation service]
  C --> PG
```

The frontend never talks to the database or the LLM. The LLM never talks to the database. Every business fact
reaches the customer through a Python service function that validates its inputs and checks permissions.

## The agent graph

```mermaid
flowchart TD
  START --> V[validate_input] --> CI[classify_intent]
  CI -->|knowledge| RK[retrieve_knowledge] --> CE[check_evidence]
  CE -->|enough| GA[generate_answer]
  CE -->|not enough| NE[respond_no_evidence]
  CI -->|product_lookup| LP[lookup_products]
  CI -->|order_status / cancel_order| VC[verify_customer]
  VC -->|not signed in / no order number| F
  VC -->|order_status| LO[lookup_order]
  VC -->|cancel_order| CO[check_order_eligibility]
  CO -->|eligible| RC[request_confirmation]
  CO -->|not eligible| F
  CI -->|human_support| T[create_support_ticket]
  CI -->|greeting / unclear / typed yes| RS[respond_simple]
  LP & LO & RC -.->|tool error| T
  GA & NE & LP & LO & RC & T & RS --> F[format_response] --> END
```

There is **no node that cancels an order**. The graph can only *issue* a confirmation token. The mutation lives in
`POST /api/orders/{n}/cancel`, which requires that token. This is the most important design decision in the
project: no text a customer types and no text a model generates can cancel an order.

## How a message flows (example: "Cancel order ORD-1002", signed in as Ayesha)

1. **Frontend** `POST /api/chat` with `Authorization: Bearer <jwt>`.
2. **`api/chat.py`** decodes the JWT → `User` row (identity is decided here, by the server). Loads the last 6
   messages of the conversation from PostgreSQL, saves the new message.
3. **`validate_input`** strips control characters, caps length.
4. **`classify_intent`** → `cancel_order`. With an LLM configured, the model returns JSON validated by a Pydantic
   model; otherwise keyword rules. Either way the order number comes from a regex over the customer's own text.
5. **`verify_customer`** checks a user is signed in.
6. **`check_order_eligibility`** calls `cancellation.check_eligibility()` → `get_order_for_customer()` (ownership)
   → `evaluate_eligibility()` (pure function: pending/processing = yes; shipped/delivered/cancelled = no) → audit row.
7. **`request_confirmation`** creates a random token, stores only its SHA-256 hash with a 10-minute expiry,
   supersedes older tokens for that order, returns the raw token in a `cancel_confirmation` card.
8. **`api/chat.py`** saves the reply — with the token stripped out — and returns it.
9. Customer presses **Cancel order** → `POST /api/orders/ORD-1002/cancel {confirmation_token}` →
   `cancellation.confirm()` locks the order row, validates token (hash, same customer, same order, unused, not
   expired), **re-evaluates eligibility**, sets `cancelled`, restocks items, marks the token used, writes an audit
   row — one transaction.

## Retrieval pipeline (`backend/app/rag/`)

| Step | File | Notes |
|---|---|---|
| Load | `loader.py` | `.md`, `.txt`, `.pdf`; front matter gives `title` and `category` |
| Chunk | `loader.py` | Split on `##` headings (one section ≈ one answer), long sections split by paragraph (~900 chars). Each chunk keeps `doc_id`, `title`, `section`, `category` |
| Embed | `embeddings.py` | `openai` = real semantic embeddings; `local` = free hashing embedder (lexical only) |
| Store | `retriever.py` | Qdrant (server or in-memory) with cosine distance; BM25 (`rank_bm25`) built in memory |
| Search | `retriever.py` | Top 20 from each, fused with **RRF**: `score = Σ 1/(60 + rank)` |
| Gate | `evidence.py` | Word coverage + vector similarity; below threshold → abstain |
| Answer | `agent/nodes.py` | LLM with "sources only, cite [n], else INSUFFICIENT_EVIDENCE"; or extractive sentences in offline mode |

Prices and stock are deliberately **not** in the knowledge base. They change daily, so they are read from
PostgreSQL at question time. Vector stores are for slow-changing text.

## Database

`users`, `products`, `inventory`, `orders`, `order_items`, `cancellation_requests`, `conversations`, `messages`,
`support_tickets`, `audit_logs`. CHECK constraints guard statuses, roles, non-negative prices/stock and positive
quantities; foreign keys tie everything together. See `backend/app/models.py`.

Tables are created with `Base.metadata.create_all()` at startup. That's fine for an MVP; the next step for a real
deployment is Alembic migrations, so schema changes don't require dropping data.

## Key concepts, explained (for a C++ developer moving to Python AI work)

- **FastAPI dependency injection.** `def chat(..., user = Depends(get_optional_user))` — FastAPI calls
  `get_optional_user` first and passes the result in, like constructor injection. `get_db` uses `yield`, so the
  code after `yield` runs when the request ends (the session is always closed, similar to RAII).
- **Pydantic models** are typed structs that validate on construction. A `ChatRequest` with an empty message
  never reaches your code; FastAPI answers 422.
- **SQLAlchemy ORM.** Classes in `models.py` map to tables. `select(Order).where(...)` builds parameterised SQL, so
  user input is never pasted into SQL strings (no SQL injection).
- **LangGraph.** A state machine: nodes are functions `(state) -> partial update`, edges decide the next node.
  `add_conditional_edges(node, router_fn, targets)` is a `switch` on the state. Compared with a free-form
  "agent loop", every path is explicit and unit-testable.
- **Embeddings.** A function from text to a fixed-length float vector where similar meaning ≈ small angle.
  Cosine similarity = dot product of normalised vectors.
- **BM25.** Classic keyword ranking (TF-IDF family). Great at exact terms like "JazzCash" or "ORD-1002".
- **RRF.** Merging two ranked lists by rank, not score, because cosine scores and BM25 scores aren't comparable.
- **Grounding / abstention.** The model may only restate retrieved text. If retrieval is weak, the safest
  answer is "I can't verify this" plus a human hand-off.
- **Why tokens for confirmation?** An LLM output like "the user confirmed" is just text. A random token that only
  the server could have issued, bound to one order and one customer, is proof the button was pressed.
