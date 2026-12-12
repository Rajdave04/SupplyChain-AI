# SupplyChain AI — Interview preparation

## What I implemented and verified

I built a Python prototype for a simulated legacy system. The supplied dataset, internal SOP and original project references are credited in the README. I tested the application locally on Windows with CPython 3.11.15, a temporary PostgreSQL cluster, pgvector and CPU MiniLM. I also verified four TLS connections through the Supabase session pooler. The reader could query the semantic view with a ten-second timeout. PostgreSQL denied raw and private reads and view writes. The audit role could insert an event, which I rolled back, and PostgreSQL denied its read, update and delete attempts.

On 12 December 2026, `python -m pytest -q` completed with 65 passing tests, zero failures and four skipped external checks. All four passed separately with `python -m pytest -q -m live --live`, covering hosted data, hosted policy retrieval, Groq tool calling and Open-Meteo. I verified local API and Streamlit startup, sign-in page rendering at two widths, the six registered tool schemas, dependency consistency, compilation and Ruff checks. I checked the hosted Auth settings and admin profile. The account holder still needs to test interactive sign-in.

During the first hosted load, the migration connection's two-minute statement timeout interrupted the CSV transfer. PostgreSQL rolled the transaction back. I set a 15-minute timeout inside the import transaction and kept the reader's ten-second limit. The retry committed 32,065 observations. I compared a normalized SHA-256 digest of the ordered hosted rows against the source and verified all 26 fields. A live Groq question selected the SQL tool and returned the exact count with a valid evidence reference.

| Interview topic | Implementation and evidence |
|---|---|
| Data fidelity | `scripts/ingest_legacy_data.py` validates the source and performs a transactional bulk load. `tests/test_database.py` compared every stored value with the 32,065-row, 26-column CSV. The migration uses exact decimal storage and source timestamps without a timezone. |
| Authentication and authorization | `backend/security.py` validates bearer tokens through Supabase Auth and looks up the role. I tested role restrictions and cross-user denials with simulated Auth responses and real local database roles. |
| Dashboard | `frontend/dashboard.py` uses the FastAPI queries in `backend/analytics.py`. I checked counts and mean delay probability for a filtered population across all ten dashboard views against pandas. |
| Assistant | `backend/agent.py` runs one LangGraph workflow. `backend/tools.py` binds six tools with trusted user and session context. Groq returned a model availability error for the original default. I selected `openai/gpt-oss-20b` from the account’s available models and verified it selected the SOP tool for a policy request. Scripted model replies exercised dispatch, authorization, streaming and budgets. The separate 30-prompt benchmark in `scripts/evaluate_agent.py` has yet to run. |
| Retrieval | `backend/rag.py` embeds headings and text with `sentence-transformers/all-MiniLM-L6-v2` on CPU. I verified four 384-dimensional vectors in Supabase. Both the local and hosted indexes returned the expected section first for six of six policy questions. Two missing-policy questions returned no qualifying match at the 0.35 cutoff. These eight questions cover one document. |
| Security | `backend/sql_reader.py` accepts a limited SQLGlot grammar and reserializes the accepted tree. `backend/store.py` enforces evidence ownership and sends observable events to an insert-only role. The local tests exercise rejected SQL and denied reads and writes. |

## One-way interview script

### 30 seconds — Introduce the project
My project is SupplyChain AI, an Agentic AI assistant designed to modernize a simulated legacy supply chain system. It combines structured logistics data, company SOP retrieval and weather information through a natural language interface. I selected Streamlit, FastAPI, LangGraph, Groq and Supabase PostgreSQL. The goal is to help operators investigate risks and make evidence-based decisions without manually querying databases or searching policy documents.

### 1 minute — Explain the problem and solution
Traditional supply chain applications provide dashboards and filters, but analysts still need to investigate operational problems manually. I designed SupplyChain AI to add a conversational layer rather than replace the underlying database. It uses an existing dataset of 32,065 historical observations and 26 columns covering transportation, inventory, suppliers, drivers, costs and risk. A single LangGraph agent selects from six tools, including Text-to-SQL, RAG, weather, analytics, risk assessment and reporting. Supabase stores the structured data and SOP vectors, while MiniLM generates embeddings locally. A restricted semantic layer and SQL validation protect the database. The assistant recommends actions, but humans remain responsible for operational decisions.

### 3 minutes — Explain end to end
The business problem is that data is available, but converting it into actionable insights requires manual effort across databases, dashboards and policies. My design simulates a legacy database by mapping readable CSV columns to abbreviated names, then exposes business-friendly read-only semantic views. A conventional Streamlit dashboard provides operational analytics without needing an LLM. I use a separate FastAPI backend for access control and service integration.

When a user asks a question, FastAPI verifies the session and passes the request to a LangGraph ReAct workflow. The Groq model chooses the required tools instead of executing every tool. For a data question it generates PostgreSQL, which is parsed and checked against approved views before execution with restricted credentials. For a policy question, the RAG tool embeds the query with MiniLM and searches pgvector. For an investigation, Python evaluates the relevant numerical conditions and the model synthesizes the evidence. External weather is optional and date-aware. The response includes sources and limitations; the design records observable tool events for auditing.

An example is the SOP escalation rule: High Risk and delay probability above 0.65. I verified that 15,440 rows match those numerical conditions. They are candidates, not confirmed incidents, because the dataset lacks shipment IDs and policy applicability context. This distinction is important: an AI assistant should not fabricate certainty. The architecture is a prototype using one dataset and one supplied SOP. Future production work would require verified operational data, approved policies, stronger evaluation and deployment controls.

## One-way video interview practice
Record a 60–90 second answer for each prompt: (1) introduce the project, (2) describe a technical challenge and its design solution, (3) explain why an agent rather than fixed RAG, (4) explain the SQL security strategy, (5) explain limitations and evaluation. Use problem → design decision → reason → example → limitation. Keep answers natural; do not memorize unsupported achievements. For behavioral questions, discuss only experiences that actually occurred while building the application.

## 100 interview questions with concise answers

### Project and business scope
1. **What is your project?** SupplyChain AI is a working local prototype that adds conversational analysis to a simulated legacy logistics database and dashboard.
2. **What problem does it solve?** It reduces manual querying and fragmented investigation by connecting structured data, policies and weather through one conversational interface.
3. **Who uses it?** Logistics analysts and dispatchers explore records; admins manage knowledge and audit access.
4. **Why supply chain instead of only cold chain?** The CSV covers transportation, warehouse, costs, suppliers, demand and other domains, so cold chain is one module.
5. **What is your contribution?** I implemented the ingestion scripts, database access controls, dashboard, API, agent workflow, policy retrieval, reports and local validation suite. The data and reference materials came from the project brief.
6. **What makes it different from a chatbot?** It can call validated tools for real calculations, retrieve policies and provide evidence rather than rely on model knowledge alone.
7. **What is legacy modernization here?** It is a simulation of old column naming and a semantic access layer, not an actual enterprise migration.
8. **Do you replace the legacy system?** No. The dashboard and data remain independently useful; the AI layer adds interaction and analysis.
9. **Why not train a model?** The MVP focuses on accessing and reasoning over existing data. Training is not necessary for this scope.
10. **Is it autonomous?** It autonomously selects read tools within limits, but does not execute operational actions.

### Data and analytics
11. **What dataset do you use?** The supplied Kaggle dynamic supply chain dataset, 32,065 rows and 26 columns.
12. **What time period?** 2021-01-01 to 2024-08-29; source timestamps have no timezone specified.
13. **What missing values did you find?** None in the supplied file; I also verified no exact duplicate rows. That does not establish data quality in every dimension.
14. **What are the risk categories?** High Risk 23,944; Moderate Risk 5,011; Low Risk 3,110.
15. **What is the row grain?** Historical observation; without entity IDs I cannot assert each row is a distinct shipment.
16. **How do you identify rows?** A technical record ID supports reproducible references, not a fabricated shipment ID.
17. **Can you track a truck over time?** Not reliably without vehicle identifiers; show GPS observation points instead.
18. **How do you interpret fulfillment?** It is a continuous observed score, not a verified percentage of orders delivered.
19. **Can you infer delay causes?** I can identify associations through descriptive statistics, but cannot establish causality from this dataset alone.
20. **How do you handle unknown units?** Preserve values and label units unknown; do not guess currency or score definitions.

### Agentic AI and LangGraph
21. **What is Agentic AI?** A system that can choose actions/tools and iterate toward a goal with controlled state and constraints.
22. **Why Agentic AI here?** Questions may need SQL, RAG, weather or combinations; adaptive routing avoids forcing a fixed pipeline.
23. **What is ReAct?** An iterative pattern where a model selects actions, observes tool results and decides what to do next.
24. **Why LangGraph?** Explicit nodes, conditional edges and state support controlled, testable multi-step execution.
25. **Why one agent?** A single model with six tools covers the MVP without multi-agent coordination overhead.
26. **What is LangChain used for?** LLM/tool interfaces and typed tool registration; LangGraph handles orchestration.
27. **What is the state?** Messages, trusted session identity, evidence, execution status and bounded budgets.
28. **How does routing work?** The model emits tool calls; the graph validates and executes them, then returns results to the reasoner.
29. **Do you call every tool?** No. A count uses SQL; a policy question uses RAG; complex investigations may use several.
30. **How do you avoid loops?** Count actual tool calls, cap recursion/time and limit SQL retries. Stop with a supported partial answer.
31. **Why Groq?** Hosted inference and tool-capable models avoid local LLM hardware. Model compatibility and limits must be verified.
32. **Why temperature zero?** It reduces sampling variability but does not guarantee deterministic or correct responses.
33. **What is tool calling?** The model emits structured arguments for a named function; trusted application code validates and executes it.
34. **How do you handle tool errors?** Return typed sanitized errors, retry only recoverable failures and explain unavailable evidence.
35. **What are the six tools?** SQL, SOP retrieval, weather, analytics, risk assessment and report generation.
36. **How do you support follow-ups?** Persist conversations with user/session ownership, reconstruct bounded context and maintain graph execution state.
37. **What is a checkpointer?** It saves graph state at execution steps; in-memory checkpoints are not durable across process restarts.
38. **Do you log the model's reasoning?** No. Log observable tool calls, inputs, outcomes and final response metadata, not hidden reasoning.
39. **What if two tools disagree?** Compare scope, timestamps and source authority, disclose conflict and avoid an unsupported conclusion.
40. **Why separate analytics from LLM?** Deterministic code or SQL performs calculations accurately and reproducibly.

### RAG and embeddings
41. **What is RAG?** Retrieve relevant documents and provide them as context to a generator for grounded responses.
42. **Why RAG here?** Company-specific SOPs contain thresholds and actions that should not depend on generic model knowledge.
43. **What is your RAG pipeline?** Parse document, split by section, embed chunks, store vectors, embed query, retrieve relevant chunks, generate cited answer.
44. **Chunking vs embedding?** Chunking divides text; embedding represents text numerically for similarity search.
45. **How do you chunk the SOP?** Preserve its short sections and keep each trigger with mitigation. Use overlapping subchunks only for longer documents.
46. **Why chunk overlap?** It preserves boundary context; excessive overlap increases duplication and retrieval noise.
47. **Why MiniLM?** Compact public sentence embedding model suitable for CPU use in a small prototype.
48. **Why 384 dimensions?** That is the chosen model's output width; vector storage must match it.
49. **What is cosine similarity?** It measures directional similarity of vectors; cosine distance is related to one minus similarity.
50. **Why pgvector?** It keeps structured data and vectors in one PostgreSQL service, simplifying MVP infrastructure.
51. **Why not Pinecone or FAISS?** Both are valid, but a separate vector service/index is unnecessary for the small knowledge base.
52. **What is Top-K?** The maximum number of matches returned. This prototype returns up to three active chunks with cosine similarity of at least 0.35 by default.
53. **What if no document matches?** Say no relevant policy was retrieved; do not invent policy or citations.
54. **How do you update SOPs?** Hash content, index the new version transactionally, retain old data until success, and track source metadata.
55. **How do you evaluate retrieval?** Use questions with known relevant sections, measure hit@k and citation correctness; report observed results only.

### SQL, database and security
56. **Why Supabase?** Managed PostgreSQL, pgvector and Auth in one service, with native SQL support.
57. **Why connection string over REST?** The agent requires validated arbitrary read SQL and transactions; native PostgreSQL supports these directly.
58. **Direct vs session pooler?** Direct for supported IPv6 networks; session pooler for IPv4 local development; verify custom-role connectivity.
59. **What is SQLAlchemy?** A Python SQL/database abstraction that manages engines, connections and transactions.
60. **What is psycopg?** The PostgreSQL Python driver underlying native connectivity.
61. **What is the semantic layer?** Readable views translate legacy fields into business-friendly names and restrict exposed data.
62. **Why three schemas?** Separate source observations, approved query interfaces and AI application data.
63. **What is Text-to-SQL?** Model generates SQL from natural language using known schema, then trusted code validates and executes it.
64. **How do you prevent invalid columns?** Provide schema metadata and check generated identifiers against allowed views/columns.
65. **What if SQL syntax fails?** Return a safe error and allow at most two correction attempts; authorization failure is not retried.
66. **Is checking SELECT enough?** No. A SELECT may contain unsafe functions, modifying CTEs or unauthorized reads; AST checks plus DB privileges are needed.
67. **What is SQLGlot?** A SQL parser used to examine the generated statement structure before execution.
68. **How do you prevent DELETE/DROP?** Reject prohibited AST operations and use a role without write/schema privileges plus read-only transactions.
69. **How do you limit costly SQL?** Approved query patterns/functions, execution timeout, output limits and resource controls.
70. **Does LIMIT affect aggregate correctness?** Aggregate the full filtered population; limit only preview results, not the input used for statistics.
71. **What is RBAC?** Permissions are assigned to roles; an agent reader and audit writer have different privileges.
72. **What is RLS?** Row-level policies limit rows by identity; native SQL does not automatically receive Supabase Auth claims.
73. **How do you protect user history?** Backend verifies tokens and checks ownership for each chat/report request; database roles and policies add defense.
74. **How do you store secrets?** Local environment variables, ignored by Git; no secrets sent to LLM or browser.
75. **What is prompt injection?** An attempt to override intended instructions via user input or retrieved content; restrict tools independently of prompts.
76. **Direct vs indirect injection?** Direct is in user input; indirect arrives in untrusted documents/tool output.
77. **What if an SOP says to drop a table?** Treat it as data, not executable instructions; tool and DB permissions deny the operation.
78. **Can you guarantee zero hallucinations?** No. Retrieval, deterministic calculations and validation reduce risk; uncertain answers remain explicit.
79. **Why audit logs?** Trace observable actions, timings, failures and source usage for troubleshooting and accountability.
80. **Are audit logs immutable?** Runtime permissions can make them append-only; database owners may still alter them, so do not claim absolute immutability.

### API, risk and evaluation
81. **Why Streamlit?** Rapid Python-based dashboards, charts and chat; less UI customization than React but suitable for MVP.
82. **Why FastAPI separately?** Centralizes authorization, typed service contracts and reusable backend logic independently of UI.
83. **Why no Docker?** User selected a simple local venv workflow. Containers could help future reproducibility but are outside scope.
84. **What external APIs are required?** Supabase Auth verifies users, Groq supplies model inference and Open-Meteo supplies requested weather. Both SQL and vector search use native PostgreSQL connections.
85. **Why not use live weather for historical records?** It describes a different time; historical weather must match the requested date and location.
86. **Can wind speed measure road congestion?** No. Weather risk and actual congestion are separate; the reference heuristic is not measured traffic.
87. **What does the SOP escalation rule say?** High Risk and delay probability >0.65; 15,440 numerical matches in supplied data, subject to policy scope.
88. **Can you apply the 4°C rule to all records?** No, cargo type and temperature unit/applicability are missing; report candidates only when appropriate.
89. **Can you divert a truck automatically?** No. The assistant recommends action; a human must verify and perform it.
90. **What is human-in-the-loop here?** Human review of recommendations, not an implemented automated approval workflow.
91. **How do you evaluate SQL accuracy?** Compare answers to independent pandas/SQL ground truth for labelled questions.
92. **How do you evaluate tool selection?** Compare chosen tools with expected tool sets; measure precision/recall or exact match.
93. **How do you measure latency?** Time real requests and report p50/p95 with sample size and environment, not guesses.
94. **How do you reduce tokens?** Limit result previews, retrieve relevant chunks only, use structured aggregates and bounded history.
95. **What if Groq fails?** Return controlled error; dashboard still works and no fabricated answer is shown.
96. **What if weather or vector search fails?** Explain that source is unavailable and return other supported findings if possible.
97. **How would you scale to one million rows?** Examine query plans, index actual filters, paginate, preaggregate repeated metrics and test workload before changing architecture.
98. **How would you support multiple organizations?** Add tenant identity, enforce tenant isolation across SQL/vector/chat/report data and test cross-tenant access; not in MVP.
99. **What is the biggest limitation?** Historical observations lack entity IDs and comprehensive policy context. Current weather is not live vehicle telemetry.
100. **How would you make it production-ready?** Verified data contracts, reviewed SOPs, stronger authorization and monitoring, measured evaluations, load testing, backup/recovery, and approved deployment processes.

## Demo script for a provisioned project
1. Open overview and verify 32,065 rows and risk counts.
2. Ask a SQL-only count question and inspect sanitized tool execution.
3. Ask the SOP temperature policy and verify the section citation.
4. Ask for high-risk escalation candidates and confirm the count and scope caveat.
5. Request a delay comparison and a report; show actual evidence.
6. Try a destructive SQL request; demonstrate denial and authorized audit event.
7. Explain missing shipment IDs and why historical data is not live tracking.

## Resume wording for the locally tested prototype
**SupplyChain AI — Agentic Supply Chain Intelligence Assistant** | Python, LangGraph, FastAPI, Streamlit, Supabase
- Designed an AI-assisted modernization prototype for legacy logistics analytics using natural language SQL queries and SOP-grounded RAG over 32,065 historical observations.
- Implemented a single LangGraph workflow with six typed tools, MiniLM retrieval over pgvector, a read-only SQL interface and append-only runtime audit logging.
- Verified all 26 source fields across 32,065 observations in a local PostgreSQL round-trip and evaluated section retrieval with eight labelled policy questions.
