# Product requirements (short)

## Problem
Small online stores answer the same questions all day — stock, price, delivery time, "where is my order", returns,
cancellations. Slow or inconsistent answers cost sales and trust; giving a chatbot free rein over orders is risky.

## Users
- **Customer (guest):** policies, product info, live stock and prices, open a ticket.
- **Customer (signed in):** all of the above, plus their own orders and cancelling unshipped orders.
- **Support staff / admin:** tickets, conversations with agent routes, orders, stock, audit log, metrics.

## Requirements (MVP) and status
| # | Requirement | Status |
|---|---|---|
| 1 | Policy/FAQ/product answers from documents, with sources | Done |
| 2 | Abstain + offer a human when documents don't cover it | Done |
| 3 | Live product, price and stock lookup from the database | Done |
| 4 | Order tracking only for the verified owner | Done |
| 5 | Cancellation: deterministic eligibility, explicit confirmation, server re-check, audit | Done |
| 6 | Human escalation creates a real ticket; failures reported honestly | Done |
| 7 | LangGraph routing with explicit nodes/edges | Done |
| 8 | FastAPI + PostgreSQL, Pydantic validation | Done |
| 9 | Web chat + small admin view | Done |
| 10 | Tests for core flows, authorization, failures | Done (76) |
| 11 | Retrieval evaluation with real numbers | Done (local embeddings); semantic-embedding run pending |
| 12 | Docker, README, deployment | Files done; Docker build and public deploy to be verified by you |

## Out of scope for the MVP
Voice, WhatsApp, multi-agent setups, multiple stores, CRM integrations, payments, returns automation.

## Success criteria
A recruiter or client can, on a phone, ask a policy question and see the source; see real stock; sign in and track
an order; fail to see someone else's order; cancel an unshipped order only via the Confirm button; and get a ticket
number when asking for a human. An admin sees every sensitive action in the audit log.

## Freelance packaging
| Package | Contents | What changes per client |
|---|---|---|
| Starter — knowledge-base assistant | RAG over their FAQs/policies with sources, abstention, ticket hand-off | Their documents, branding, eval set from their inbox |
| Standard — connected assistant | + live catalogue/stock, customer login, order tracking | Integration with their store (Shopify/WooCommerce/custom DB) replaces `services/` |
| Advanced — controlled operations agent | + selected actions (cancellations, address changes) with confirmation, audit log, admin desk | Their business rules, approval policy, hosting, retention |

Scope and price each job after discovery. Hosting, LLM usage and maintenance are recurring costs to agree upfront.
