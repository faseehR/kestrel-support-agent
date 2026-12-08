# Industry-Ready + Freelance Portfolio Project
## AI Customer Support & Business Operations Agent

**Project positioning:** AI Engineer | LLM Applications | RAG | AI Agents | Python Backend  
**Purpose:** Build one production-minded project that demonstrates skills valued in AI/LLM engineering roles and can also be offered as a practical freelance solution to small and medium-sized businesses.

---

## 1. Project overview

Build an AI-powered customer support and business operations agent for a fictional online store. A customer can ask questions in natural language, find product information, check stock, track an order, request a cancellation, or ask for a human support representative.

The system should not behave like a basic chatbot that only generates text. It should retrieve information from trusted business documents, call controlled backend tools when an action or live data is required, verify permissions, and ask for confirmation before making important changes.

Use a fictional store and synthetic customer/order data for the portfolio demo. Do not use real customer information.

### The business problem

Small businesses receive repeated questions such as:

- Is this product available?
- What is the price and delivery time?
- Where is my order?
- What is your return or refund policy?
- Can I cancel my order?
- Can I speak to a human?

Answering these questions manually takes time and can lead to slow responses or inconsistent information. This project demonstrates how an AI agent can handle routine questions while keeping business actions controlled and auditable.

### What the finished demo should prove

A recruiter or potential client should be able to see that you can:

1. Build and deploy a Python backend using FastAPI.
2. Create a reliable RAG pipeline over business documents.
3. Implement an agent workflow using LangGraph.
4. Connect an LLM to real application tools without giving it unrestricted database access.
5. Design safe, permission-aware actions and human approval.
6. Store and retrieve application data using PostgreSQL.
7. Build a usable web chat interface.
8. Test retrieval quality, tool behaviour, security and failure cases.
9. Deploy the application and explain its architecture and limitations.

---

## 2. Target users and use cases

### Customer

A customer can:
- Ask questions about products, shipping, returns and store policies.
- Ask for product details and current stock.
- Track an order after passing the application's customer-verification step.
- Request cancellation if the order is eligible.
- Confirm or decline a proposed cancellation.
- Request help from a human.

### Store administrator / support staff

An administrator or support agent can:
- View conversations and escalated support requests.
- Review order and inventory information.
- See the reason an action was allowed or rejected.
- Update product, stock and policy data through controlled admin functionality.
- Review basic usage and evaluation results.

For the first release, keep the admin interface simple. A full enterprise CRM is not required.

---

## 3. Core functionality

### A. Business knowledge assistant (RAG)

Create a small, realistic knowledge base containing:
- Product descriptions and specifications.
- Shipping and delivery information.
- Return and refund policies.
- Frequently asked questions.
- Warranty information, if relevant.

Pipeline:

1. Load PDF, Markdown, TXT or other selected document formats.
2. Extract and clean the text.
3. Split text into meaningful chunks.
4. Attach metadata such as document name, section and category.
5. Generate embeddings.
6. Store vectors in a vector database.
7. Retrieve relevant chunks for a customer question.
8. Generate an answer using the retrieved evidence.
9. Include source references in the answer where possible.

Use hybrid retrieval if it adds value: combine semantic/vector search with keyword search (BM25), then combine rankings using Reciprocal Rank Fusion (RRF). Add reranking only after you have a working baseline and a way to evaluate whether it improves results.

**Important:** If the knowledge base does not contain the answer, the assistant should say it cannot verify the information and offer escalation. It must not invent prices, policies, delivery promises or product specifications.

### B. Live product and inventory lookup

The agent should call backend tools for current product data rather than relying on old vector-store content.

Example tools:
- `search_products(query)`
- `get_product_details(product_id)`
- `check_inventory(product_id)`

Return data from the application database. Validate all tool inputs and handle missing products, unavailable stock and database errors.

### C. Secure order tracking

Create synthetic customers and orders in PostgreSQL.

The user must complete a simple verification step before accessing an order. For a portfolio demo, this can use a demo login or a deliberately simplified verification flow, clearly labelled as a demo. Do not treat an order number alone as sufficient authorization.

Example tool:
- `get_order_status(order_id, authenticated_customer_id)`

The backend must enforce ownership. The LLM must never decide whether a customer is authorized.

### D. Safe cancellation workflow

The agent may explain the cancellation policy and check eligibility, but it must not immediately cancel an order just because the user asks.

Workflow:

1. Verify the customer.
2. Retrieve the order from the database.
3. Check cancellation eligibility using deterministic backend rules.
4. Explain the result and any relevant conditions.
5. Ask the customer for explicit confirmation.
6. Re-check eligibility on the backend.
7. Perform the cancellation only after confirmation.
8. Record the action in an audit log.
9. Return the actual result from the backend.

Example tools:
- `check_cancellation_eligibility(order_id, customer_id)`
- `cancel_order(order_id, customer_id, confirmation_token)`

The confirmation token or equivalent server-side mechanism must be generated and validated by the backend. Never trust a model-generated statement that the customer has confirmed.

### E. Human escalation

If the question is unclear, the evidence is insufficient, a tool fails, or the customer asks for a human, create a support ticket.

Store:
- Ticket ID.
- Customer ID, where available.
- Conversation summary.
- Customer's issue.
- Escalation reason.
- Status and creation time.

The assistant should clearly tell the customer when a ticket has actually been created. Do not claim success if the backend action failed.

---

## 4. Agent workflow with LangGraph

Use LangGraph to make the workflow explicit and testable. A possible high-level flow is:

```text
Customer message
       |
Input validation and conversation context
       |
Intent / route selection
       |
       +---- Product, FAQ or policy question
       |          |
       |       RAG retrieval
       |          |
       |       Evidence check
       |          |
       |       Grounded answer or escalation
       |
       +---- Product or stock lookup
       |          |
       |       Authorized database tool
       |          |
       |       Response from actual data
       |
       +---- Order tracking
       |          |
       |       Authentication / ownership check
       |          |
       |       Order lookup
       |          |
       |       Response from actual data
       |
       +---- Cancellation request
       |          |
       |       Verify customer and order
       |          |
       |       Deterministic eligibility check
       |          |
       |       Ask for confirmation
       |          |
       |       Backend re-check and cancellation
       |          |
       |       Audit log
       |
       +---- Human support
                  |
               Create ticket
                  |
               Confirm actual result
```

Possible LangGraph nodes:
- `validate_input`
- `classify_intent`
- `retrieve_knowledge`
- `check_evidence`
- `call_business_tool`
- `verify_customer`
- `check_order_eligibility`
- `request_confirmation`
- `execute_approved_action`
- `create_support_ticket`
- `format_response`

Use conditional edges to route the request. Keep sensitive business rules in normal Python backend functions, not in prompts. Use graph state to pass only the data required by each node. Add checkpoints or conversation persistence when the basic workflow is stable.

---

## 5. Recommended technology stack

Choose a small, consistent stack. Do not add technologies only to make the project look more advanced.

| Area | Recommended technology | Why |
|---|---|---|
| Language | Python | Main backend and AI development |
| API | FastAPI + Pydantic | Typed, validated REST APIs |
| Agent workflow | LangGraph | Explicit routing and controlled tool workflows |
| LLM | Provider adapter for OpenAI or another available provider | Keep the model provider replaceable |
| Embeddings | An embedding model compatible with the selected provider | Convert knowledge chunks into vectors |
| Vector database | Qdrant | Store and retrieve document embeddings |
| Keyword retrieval | BM25, for example with a suitable Python library | Exact terms and product names |
| Main database | PostgreSQL | Users, products, inventory, orders, tickets and audit logs |
| Frontend | React or Next.js with TypeScript | Customer chat and a small admin view |
| Testing | pytest | Backend, workflow and security tests |
| Packaging | Docker and Docker Compose | Reproducible local setup and deployment |
| Version control | Git and GitHub | Collaboration and portfolio visibility |
| Optional automation | n8n | Send notifications or connect an external workflow after the core app works |

You may use an existing framework or library when justified. First make a simple working version; optimize only after you can measure a real problem.

---

## 6. Suggested database design

Start with these tables:

- `users`: user identity and authentication details.
- `products`: product name, description, price and active status.
- `inventory`: product ID, available quantity and last updated time.
- `orders`: customer ID, order status, total and timestamps.
- `order_items`: products and quantities belonging to each order.
- `support_tickets`: customer issue, summary, status and timestamps.
- `conversations`: conversation/session metadata.
- `messages`: user and assistant messages.
- `audit_logs`: sensitive actions, actor, action, target, outcome and timestamp.

Use foreign keys and database constraints. Store passwords using a suitable password-hashing algorithm if implementing local authentication; never store plain-text passwords. Keep secrets in environment variables and never commit `.env` files.

---

## 7. API design

Possible endpoints:

```text
POST   /api/auth/register
POST   /api/auth/login
POST   /api/chat
GET    /api/products
GET    /api/products/{product_id}
GET    /api/orders/{order_id}
POST   /api/orders/{order_id}/cancellation-check
POST   /api/orders/{order_id}/cancel
POST   /api/support-tickets
GET    /api/support-tickets
GET    /api/admin/metrics
```

These are proposed routes, not a requirement to implement all of them immediately. Protect customer-specific and admin endpoints with authentication and authorization. Do not expose internal tools directly to unauthenticated users.

---

## 8. User interface

### Customer interface

Build a clean chat page with:
- Conversation history.
- Message input and send action.
- Loading state.
- Clear error messages.
- Source references for knowledge-base answers.
- Product cards when product results are returned.
- Order status presented from actual database results.
- Explicit confirmation UI for cancellation.
- Human support / ticket status.

### Admin interface

A small admin page can show:
- Product and stock records.
- Recent orders.
- Support tickets and their statuses.
- Recent sensitive actions from audit logs.
- Basic request counts and escalation counts.

Do not spend too much time on animations or elaborate design. A reliable end-to-end workflow is more important than a visually complex dashboard.

---

## 9. Evaluation and testing

A professional AI project needs evidence that it works. Create a small test dataset of realistic questions and expected evidence/actions.

### RAG evaluation

Measure:
- **Recall@K:** whether relevant knowledge chunks appear in the top K results.
- **Precision@K:** how many retrieved chunks are relevant.
- **MRR:** how highly the first relevant result is ranked.
- **Answer faithfulness:** whether the answer is supported by retrieved evidence.
- **Answer relevance:** whether it answers the user's question.

Compare at least:
1. Vector search baseline.
2. BM25 baseline.
3. Hybrid retrieval.
4. Hybrid retrieval with reranking, if implemented.

Record the test set, configuration and actual results. Do not invent or exaggerate scores.

### Agent and tool evaluation

Test:
- Product exists and product does not exist.
- Stock available and stock unavailable.
- Correct customer tracking their own order.
- Customer attempting to access another person's order.
- Eligible and ineligible cancellation.
- User declines cancellation confirmation.
- Duplicate cancellation request.
- Database or LLM provider failure.
- Unsupported policy question.
- Human escalation request.

### Security checks

- Users cannot read another customer's order.
- The LLM cannot bypass backend authorization.
- The LLM cannot execute arbitrary SQL.
- Tools accept validated, narrowly scoped arguments.
- Cancellation requires explicit server-validated confirmation.
- Sensitive actions create audit records.
- Secrets and personal data are not exposed in logs or source control.
- Rate limits and file-upload validation are considered before public deployment.

---

## 10. Build plan and milestones

Work in small, demonstrable milestones. Run the application and tests after each milestone.

### Milestone 1 — Define and scaffold

- Create a clear repository structure.
- Write a short product requirements document.
- Define synthetic demo data and database schema.
- Set up FastAPI, PostgreSQL and environment configuration.
- Add health-check endpoint and basic tests.

**Deliverable:** Backend starts locally and connects to the database.

### Milestone 2 — Build ordinary business APIs

- Add product and inventory models.
- Add order and order-item models.
- Seed synthetic data.
- Implement and test product, inventory and order services.
- Add demo authentication and customer ownership checks.

**Deliverable:** The application can return real product, stock and order data from PostgreSQL.

### Milestone 3 — Build the RAG pipeline

- Create sample policy, FAQ and product documents.
- Implement parsing, chunking and metadata.
- Generate and store embeddings in Qdrant.
- Implement retrieval and evidence-grounded answers.
- Add source references.
- Add a small retrieval evaluation dataset.

**Deliverable:** The assistant answers supported questions and admits when evidence is missing.

### Milestone 4 — Add LangGraph routing and tools

- Implement intent routing.
- Connect RAG, product lookup, inventory lookup and order tracking.
- Add tool input validation and error handling.
- Add human escalation.
- Test each route independently.

**Deliverable:** One chat endpoint can route common requests to the correct capability.

### Milestone 5 — Add safe cancellation

- Implement deterministic cancellation rules.
- Add confirmation step.
- Re-check eligibility on the server before mutation.
- Add audit logging.
- Test refusal, expiry, duplicate requests and unauthorized access.

**Deliverable:** A complete cancellation workflow that cannot be triggered by an unsupported model claim.

### Milestone 6 — Build the frontend

- Implement customer chat.
- Show sources and structured product/order information.
- Add login or demo access.
- Add explicit cancellation confirmation.
- Add a minimal admin/support view.

**Deliverable:** A recruiter or client can use the system without calling APIs manually.

### Milestone 7 — Test, package and deploy

- Add integration and security tests.
- Run RAG and agent evaluation.
- Add Dockerfiles and Docker Compose.
- Configure deployment and environment variables.
- Add logging and useful error messages.
- Verify the public deployment from a separate browser/device.

**Deliverable:** A reproducible, publicly accessible demo with no secrets or real customer data.

### Milestone 8 — Portfolio presentation

Create:
- A strong GitHub README.
- Architecture diagram.
- Screenshots or a short demo video.
- Setup instructions.
- API documentation.
- Evaluation report with actual results.
- Security and limitations section.
- A short LinkedIn post explaining the business problem and design decisions.

**Deliverable:** A project that can be discussed in an AI Engineer interview and shown to freelance clients.

---

## 11. Minimum viable product (MVP)

Do not build every possible feature before releasing a working version.

The first public demo must have:

- Product/FAQ/policy RAG with sources.
- Live product and stock lookup.
- Secure demo order tracking.
- Cancellation eligibility check and explicit confirmation.
- Human support ticket creation.
- LangGraph workflow routing.
- FastAPI backend and PostgreSQL.
- A simple React/Next.js chat UI.
- Tests for core flows and authorization.
- Docker setup, README and deployment.

Voice, WhatsApp, multi-agent systems, complex analytics, multiple stores and advanced CRM integrations are future enhancements—not MVP requirements.

---

## 12. How this project helps with employment

This project provides concrete interview evidence for:

- Python and FastAPI backend development.
- REST API design and Pydantic validation.
- RAG architecture and retrieval evaluation.
- Embeddings, vector search, BM25 and hybrid retrieval.
- LangGraph state, nodes, conditional routing and tool calling.
- LLM grounding, structured outputs and failure handling.
- PostgreSQL schema design and authorization.
- Testing, Docker, deployment and documentation.
- Responsible AI engineering: deterministic business rules, human approval and auditability.

It is relevant to roles such as:
- Junior AI Engineer.
- Generative AI Developer.
- LLM Application Developer.
- RAG Engineer / RAG Developer.
- AI Agent Developer.
- Python Backend Developer working on AI products.
- AI Automation Engineer.

A project does not guarantee employment. Its value comes from being implemented, tested, deployed and clearly explained—not from the number of technologies listed in the README.

---

## 13. How this project can become a freelance service

Offer it as a configurable AI customer-support assistant for a client's business.

Possible client types:
- E-commerce stores.
- Small retailers.
- Service businesses with FAQs and appointment policies.
- Businesses receiving repeated support questions.

Potential service packages:

### Starter — Knowledge-base chatbot
- Ingest approved FAQs, product information and policies.
- Answer questions using RAG.
- Include source references.
- Escalate unanswered questions to a human.

### Standard — Business-connected assistant
- Everything in Starter.
- Connect product catalogue and inventory.
- Add customer login and order tracking.
- Add support ticket creation.

### Advanced — Controlled AI operations agent
- Everything in Standard.
- Add selected business actions such as cancellation requests.
- Require explicit confirmation and server-side authorization.
- Add audit logs, admin controls and reporting.

Each client will have different systems, data quality, security requirements and integration costs. Scope and price each job after discovery; do not promise that one generic demo can connect to every client's platform without customization.

For a real client deployment:
- Use the client's approved data and integrations.
- Define data retention and access permissions.
- Separate each client's data and credentials.
- Obtain approval before actions that affect orders or customers.
- Provide a human fallback.
- Agree on hosting, maintenance, support and usage costs.

---

## 14. What not to do

- Do not let the LLM make authoritative decisions about stock, order ownership or cancellation eligibility.
- Do not give the LLM unrestricted SQL or shell access.
- Do not fabricate product details, policies, order status or evaluation results.
- Do not claim that a chatbot is production-ready just because it works locally.
- Do not add Kubernetes, multiple agents, voice, or complex infrastructure before the MVP works.
- Do not use real customer data in the public demo.
- Do not list a library or technique on your resume unless you can explain and demonstrate your use of it.

---

## 15. Definition of done

The project is ready to showcase when:

- A new developer can run it by following the README.
- The deployed demo works from a separate device/browser.
- RAG answers include supporting sources and abstain when evidence is missing.
- Product, stock and order answers come from the database.
- Customer authorization is enforced by the backend.
- Cancellation requires server-validated confirmation and is audit-logged.
- Human escalation creates a real ticket in the demo database.
- Core success and failure cases have automated tests.
- Retrieval and agent evaluation results are documented honestly.
- The architecture, limitations and trade-offs can be explained in an interview.
- The demo can be adapted to a real business after client-specific discovery.

---

## 16. Instructions for Claude: act as my mentor and implementation partner

I am a FAST-NUCES Computer Science graduate from Lahore, Pakistan. I have around two years of freelance full-stack development experience and completed a three-month MERN Stack internship. I am transitioning toward AI Engineering, especially LLM applications, RAG and AI agents. I am stronger in C++ than Python, so explain Python and AI concepts in beginner-friendly language while keeping correct technical terminology.

Help me build this project efficiently and understand what I am building.

### Your working rules

1. **Start by asking for and auditing my existing repository** if I provide one. Inspect the actual files, README, dependencies, environment setup and current implementation before proposing changes. Do not assume that anything is implemented.
2. Classify each feature as `implemented`, `partially implemented`, `missing`, `broken` or `unverified`.
3. Do not rewrite working code without a clear reason. Prefer small, reviewable changes.
4. Work milestone by milestone. Do not jump ahead while the current milestone is broken.
5. Before writing code for a significant feature, explain:
   - What problem it solves.
   - The concept behind it.
   - Why this technology or design is appropriate.
   - How data moves through it.
6. Explain important code in simple language, including key functions, classes, inputs, outputs and error handling. Avoid unexplained large code dumps.
7. Give exact file paths and commands. Keep the repository structure consistent.
8. Use type hints, Pydantic models, clear names, modular code and useful comments. Avoid unnecessary abstraction.
9. Add tests with each important feature. Include success, invalid-input, failure and authorization cases.
10. Never invent API keys, credentials, dataset contents, test results or deployment success.
11. Keep secrets in environment variables. Provide an `.env.example` with placeholders, not real secrets.
12. Use synthetic data for the demo. Make it clear which data is synthetic.
13. Keep the LLM away from unrestricted database access. Enforce permissions and business rules in backend code.
14. Prefer the simplest architecture that meets the requirements. Explain trade-offs before adding another framework or service.
15. Maintain a `PROJECT_STATUS.md` with completed work, current issues, commands, tests and the next exact task.
16. At the end of each milestone, provide:
   - What was built.
   - Concepts I learned.
   - Files changed.
   - Commands to run.
   - Tests and their actual results.
   - Known limitations.
   - The next milestone.
17. Do not claim a feature is complete until it runs and its relevant tests pass.
18. Prioritize a working, secure, deployed MVP over unnecessary advanced features.

### First task

Begin with a repository audit and a short implementation plan. If no repository exists yet, help me create the project skeleton and complete Milestone 1. Keep the goal in view: one demonstrable project that helps me qualify for junior AI/LLM roles and gives me a credible, customizable service to offer freelance clients.
