# Project status

_Last updated: 2 November 2026_

## Feature status
| Feature | Status | Evidence |
|---|---|---|
| FastAPI backend, config from env, health check | implemented | `GET /api/health`; tests |
| PostgreSQL schema with constraints, synthetic seed data | implemented | tests pass on PostgreSQL 16 |
| JWT auth (register/login/me), bcrypt | implemented | `test_api_basics.py` |
| Product search + live stock tool | implemented | tests, browser walkthrough |
| Order tracking with ownership enforcement | implemented | `test_orders_and_cancellation.py` |
| Safe cancellation (token, expiry, re-check, restock, audit) | implemented | 14 cancellation tests, browser walkthrough |
| Support tickets + escalation on tool failure | implemented | tests |
| RAG: chunking, Qdrant, BM25, RRF, evidence gate, citations | implemented | tests + `eval/results/` |
| LangGraph routing (rules offline / LLM JSON online) | implemented | tests with a fake LLM; real OpenAI SDK path exercised against a local OpenAI-compatible stub |
| Next.js chat + sign-in + admin desk | implemented | production build + lint clean; Playwright walkthrough with screenshots |
| Retrieval evaluation | implemented (local embeddings) | `docs/EVALUATION.md` |
| Semantic-embedding evaluation | unverified | needs an API key |
| Real LLM provider (OpenAI/Groq/Gemini) | unverified | needs an API key |
| Docker images + compose | unverified | files written; no Docker daemon in the build environment |
| Qdrant server mode (`QDRANT_URL`) | unverified | in-memory Qdrant tested; server mode uses the same client API |
| Public deployment | missing | follow `docs/DEPLOYMENT.md` |
| Alembic migrations, LangGraph checkpoints, reranking, LLM-judge faithfulness eval | missing (post-MVP) | |

## Test results (actual runs)
- `pytest` on SQLite: **76 passed**
- `pytest` on PostgreSQL 16: **76 passed**
- `npm run build` and `npx eslint src`: clean

## Commands
```bash
# backend
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload
pytest
python -m eval.run_retrieval_eval
python -m app.seed --reset          # wipe and reseed the database

# frontend
cd frontend && npm install && npm run dev

# everything
docker compose up --build
```

## Current issues
- Offline rule routing sends "Do you have <non-product thing>?" to the catalogue (honest "not found", but not ideal).
- Evidence gate misses some paraphrases with local embeddings (4 of 38 in the eval set).

## Next exact tasks
1. `docker compose up --build` locally and fix anything that differs from the non-Docker run.
2. Get a free LLM key (Groq or Gemini), set `LLM_*`, chat through every example prompt.
3. Deploy: Neon → Render → Vercel (docs/DEPLOYMENT.md); verify from your phone.
4. Run the retrieval eval with semantic embeddings and add the row to `docs/EVALUATION.md`.
5. Record a 90-second demo video; post on LinkedIn (draft in `docs/LINKEDIN_POST.md`).
