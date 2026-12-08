# Security model and limitations

## What is enforced, and where

| Rule | Enforcement |
|---|---|
| Identity | Signed JWT (HS256, `JWT_SECRET`), decoded in `security.py`. The chat text and the LLM never establish identity. |
| Passwords | bcrypt hashes. Login gives one message for unknown email and wrong password. |
| Order ownership | `get_order_for_customer()` is the only customer path to an order. Foreign orders → same 404 as missing, plus an `order_access_denied` audit row. |
| No arbitrary SQL | Tools are fixed Python functions with typed arguments; queries are parameterised; LIKE wildcards are escaped. |
| Cancellation | Deterministic rules; random token (only its SHA-256 hash stored), bound to order + customer, single-use, 10-minute expiry, superseded by newer requests; eligibility re-checked under a row lock; one transaction with restock + audit. |
| Prompt injection | Retrieved text and customer text are framed as data in prompts. More importantly, an injected instruction can't do damage: the model has no tools that read other customers' data or change orders. |
| Admin | `require_admin` dependency on the whole `/api/admin` router; self-registration can only create customers. |
| Audit | Eligibility checks, confirmation issued, cancellations, rejections (with reason), declines, access denials, failed logins, ticket creation/status changes, stock/price changes, reindexing. |
| Input limits | Pydantic validation (message ≤ 2000 chars, email format, password ≥ 8, stock ≥ 0, ticket status enum). |
| Abuse | In-memory per-IP rate limit on chat, login, register and tickets (default 30/min). |
| Errors | A global handler returns "Internal server error" without stack traces; details go to server logs. |
| Secrets | Only from environment variables; `.env` is git-ignored; `.env.example` has placeholders. Production refuses to start with the default JWT secret. |
| Containers | Both images run as non-root users. |

## Known limitations (be upfront about these in interviews)

- **Demo credentials are public** while `DEMO_MODE=true`, including the admin account. Anyone can reset demo data
  or edit stock on the public demo. That's intended for a portfolio; set `DEMO_MODE=false` and remove the seed
  accounts for anything real.
- **JWT in localStorage.** Simple, but readable by any XSS. Production: httpOnly, SameSite cookies + CSRF protection.
  No token revocation or refresh tokens.
- **Rate limiting is per process and in memory.** Multiple instances or restarts reset it. Use Redis or the
  platform's limiter. There is no CAPTCHA on registration.
- **No migrations.** `create_all` only creates missing tables; schema changes need Alembic.
- **Local embeddings are lexical.** They're a free fallback, not semantic search. Paraphrases can be missed.
- **Rule-based routing in offline mode** is keyword-based; unusual phrasings can be misrouted (e.g. "Do you have a
  loyalty programme?" routes to the product catalogue, which then honestly says it found nothing).
- **Conversation memory** is the last 6 messages from PostgreSQL; there are no LangGraph checkpoints yet.
- **File-upload ingestion** isn't exposed through the API; documents are added to `knowledge_base/` and reindexed
  by an admin. Exposing uploads would need type/size validation and malware scanning.
- **Not verified here:** building the Docker images (no Docker daemon was available while building this project)
  and running against a Qdrant server (the in-memory Qdrant was used). Both use the same code paths but should be
  checked on your machine with `docker compose up --build`.
- **Personal data.** Messages are stored indefinitely. A client deployment needs a retention policy, a way to delete
  a customer's data, and a decision on what is sent to the LLM provider.
