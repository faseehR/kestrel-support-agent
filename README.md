# Kestrel Outdoor — AI Customer Support & Operations Agent

An AI support agent for a fictional trekking-gear store in Lahore. Customers ask in plain language; the agent
answers policy questions from the store's documents **with sources**, reads **live** prices, stock and orders from
PostgreSQL, lets a **verified** customer cancel an unshipped order **only after they press Confirm**, and opens a
real support ticket when it can't help.

> All customers, orders and products are synthetic. No real personal data is used.

**Stack:** Python · FastAPI · Pydantic · LangGraph · Qdrant + BM25 hybrid retrieval (RRF) · PostgreSQL ·
SQLAlchemy · JWT auth · Next.js 16 + TypeScript + Tailwind · pytest · Docker

![Chat with a cancellation confirmation](docs/screenshots/chat-cancel.png)

## What it demonstrates

| Capability | How it works | Where |
|---|---|---|
| Grounded answers (RAG) | Markdown/TXT/PDF → section chunks with metadata → embeddings in Qdrant + BM25 index → Reciprocal Rank Fusion → evidence gate → answer with `[n]` citations | `backend/app/rag/` |
| Refuses to guess | If retrieved text doesn't cover the question, it says it can't verify and offers a human | `rag/evidence.py` |
| Live business data | Prices, stock and orders come from the database through narrow, validated tool functions — never from the LLM or the vector store | `services/products.py`, `services/orders.py` |
| Explicit agent workflow | LangGraph `StateGraph` with conditional routing; every reply carries the route it took (shown in the UI) | `backend/app/agent/` |
| Authorization in code | Identity comes from a signed JWT. Another customer's order returns the same 404 as a missing one, and the attempt is audit-logged | `services/orders.py` |
| Safe cancellation | Deterministic rules → single-use, expiring, hashed server token → Confirm button → eligibility **re-checked** → cancel + restock + audit, in one transaction. Typing "yes" does nothing. | `services/cancellation.py` |
| Human escalation | Customer request, tool failure or missing evidence → a real ticket row; failures are never reported as success | `services/tickets.py` |
| Admin desk | Metrics, tickets, conversations with agent routes, orders, stock editing, audit log, demo reset | `frontend/src/app/admin/` |
| Works without an API key | Offline mode: rule-based routing + extractive answers copied from sources. Add any OpenAI-compatible key to switch on LLM routing and generation | `llm/provider.py` |

## Run it locally

**Option A — Docker (everything):**
```bash
cp .env.example .env          # optional: add LLM_API_KEY
docker compose up --build
# Chat: http://localhost:3000   API docs: http://localhost:8000/docs
```

**Option B — without Docker** (Python 3.12+, Node 20+, a PostgreSQL database):
```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env                                  # edit DATABASE_URL
uvicorn app.main:app --reload                            # creates tables, seeds demo data, builds the index

# frontend (new terminal)
cd frontend
npm install
cp .env.example .env.local
npm run dev                                              # http://localhost:3000
```
No PostgreSQL handy? `DATABASE_URL=sqlite:///./demo.db` works for quick local trials.

### Demo accounts (synthetic)
| Account | Password | Good for |
|---|---|---|
| ayesha@demo.kestrel.pk | Demo@1234 | ORD-1002 can be cancelled; ORD-1003 has shipped (refused) |
| bilal@demo.kestrel.pk | Demo@1234 | Try to open Ayesha's ORD-1002 — you'll be refused |
| admin@demo.kestrel.pk | Admin@1234 | Support desk, audit log, stock, demo reset |

### Things to try
- "How long does delivery take to Karachi?" → cited answer
- "Is there a loyalty points programme?" → declines to guess, offers a human
- "Do you sell kayaks?" → checks the live catalogue and says it has none
- "Is the Summit Pro 4 Tent in stock?" → live stock (change it in Admin → Stock and ask again)
- Signed in as Ayesha: "Cancel order ORD-1002", then type "yes" (nothing happens), then press **Cancel order**
- Expand **Route** under any reply to see the LangGraph path

## Tests and evaluation
```bash
cd backend
pytest                                                                         # SQLite
TEST_DATABASE_URL=postgresql://support:support@localhost:5432/support_test pytest   # PostgreSQL
python -m eval.run_retrieval_eval                                              # retrieval metrics
```
76 tests cover auth, ownership, every cancellation refusal path (reuse, expiry, wrong order, made-up token,
re-check after shipping, decline), RAG grounding/abstention, LLM failure fallbacks, escalation and admin protection.

Retrieval results (local hashing embeddings, 38 answerable + 8 unanswerable questions — see
[docs/EVALUATION.md](docs/EVALUATION.md)):

| Mode | Recall@1 | Recall@3 | MRR |
|---|---|---|---|
| Vector | 0.816 | 0.974 | 0.877 |
| BM25 | 0.816 | 0.974 | 0.884 |
| **Hybrid (RRF)** | **0.868** | 0.974 | **0.914** |

## Documentation
- [Architecture & how the code works](docs/ARCHITECTURE.md) — diagrams, data flow, key concepts explained
- [Deployment guide](docs/DEPLOYMENT.md) — Neon + Render + Vercel, step by step
- [Evaluation](docs/EVALUATION.md) — method, actual numbers, known failure cases
- [Security & limitations](docs/SECURITY.md)
- [Product requirements](docs/PRD.md) · [Project status](PROJECT_STATUS.md) · [LinkedIn post draft](docs/LINKEDIN_POST.md)
- Interactive API reference: `/docs` on the running backend (FastAPI OpenAPI)

## API overview
| Method | Path | Auth |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` · GET `/api/auth/me` | — / token |
| POST | `/api/chat` | optional |
| GET | `/api/products?q=`, `/api/products/{id}` | — |
| GET | `/api/orders`, `/api/orders/{order_number}` | customer |
| POST | `/api/orders/{n}/cancellation-check`, `/cancel`, `/cancel/decline` | customer |
| POST/GET | `/api/support-tickets` | optional / token |
| GET/PATCH/POST | `/api/admin/*` (metrics, tickets, orders, products, inventory, audit-logs, conversations, reindex, reset-demo) | admin |
| GET | `/api/health`, `/api/meta` | — |

## Project layout
```
backend/
  app/
    agent/        LangGraph state, intent routing, nodes, graph
    rag/          loader/chunker, embeddings, hybrid retriever, evidence gate, index
    services/     products, orders, cancellation, tickets, audit, conversations (business rules live here)
    api/          FastAPI routers
    llm/          provider adapter (any OpenAI-compatible API)
    models.py     database tables + constraints      seed.py  synthetic data
  knowledge_base/ the store's policy + product documents (synthetic)
  eval/           retrieval eval set, script and results
  tests/          pytest suite
frontend/         Next.js app: chat (/), sign-in (/login), support desk (/admin)
docs/             architecture, deployment, evaluation, security, PRD
```

## Adapting it for a client
Replace `backend/knowledge_base/` with the client's approved documents, map their catalogue/order system into
`services/` (or swap the services for API calls to Shopify/WooCommerce etc.), then re-run the evaluation with
questions from their real support inbox. See "Freelance packaging" in [docs/PRD.md](docs/PRD.md).
