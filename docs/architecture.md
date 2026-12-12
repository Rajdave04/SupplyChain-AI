# Architecture

## High-level design
```mermaid
flowchart TD
 U[Analyst or admin] --> S[Streamlit UI]
 S --> F[FastAPI authentication and authorization]
 F --> D[Dashboard repository]
 F --> A[LangGraph single ReAct agent]
 A <--> G[Groq LLM]
 A <--> T[Six validated tools]
 T --> V[Semantic SQL views - restricted role]
 D --> V
 T --> R[MiniLM and pgvector retrieval]
 T --> W[Open-Meteo]
 F --> P[Assistant tables and audit writer]
 V --> L[Legacy raw table]
 R --> P
```
The database and LLM are separate integrations, not exposed directly to the browser. The dashboard bypasses the LLM. Local embeddings run in backend CPU memory and are loaded once per process. Use native PostgreSQL TLS connections, with distinct database permissions for migrations, query reads and application operations.

## Agent low-level design
```mermaid
flowchart TD
 S[Start] --> I[Input and session validation]
 I --> A[Reasoner with system prompt]
 A --> B{Tool calls?}
 B -- Yes --> C[Validate permissions, arguments and budget]
 C --> D[Execute tools and record observable events]
 D --> A
 B -- No --> E[Validate output and citations]
 E --> F[Final response]
 C -- Budget exhausted --> X[Controlled partial response]
```
Use LangGraph message reducer, ToolNode or equivalent bounded dispatch, conditional edges, one reasoner. The state contains messages, request ID, verified user/session references, tool outputs/evidence, remaining budget, retry counts and status. Do not let user text override identity or budget. System prompt supplied consistently on every invocation, including UI requests. Count actual tool invocations (including parallel calls) up to 10; graph recursion and wall-clock budget also bounded. Retry SQL syntax/schema errors at most twice; security rejection is terminal for that query. No unconditional tool calls. Tool outputs are data, not privileged instructions.

## Memory, API and streaming
Persist chat sessions/messages in Supabase; check ownership on every access. MVP can reconstruct bounded recent context from durable messages and use an in-memory checkpointer for execution; do not claim restart-persistent graph checkpoints unless implemented. Avoid replaying unbounded history or duplicate tool side effects. Stream typed events (`tool_started`, `tool_finished`, `answer_delta` if supported, `final`, `error`) via SSE or NDJSON with request IDs. UI renders final validated content; if streaming unvalidated text, label provisional or buffer until validated. Keep an ordinary nonstreaming endpoint. Record sanitized tool input/output summaries, duration and outcome, not hidden chain of thought.

## Data paths
CSV -> validated transactional ingestion -> legacy schema -> semantic views -> dashboard/SQL tool. SOP -> section-aware chunks -> MiniLM 384-vector -> pgvector cosine retrieval -> evidence. Weather uses explicit point/date, not inferred active vehicle. Analytics and risk use SQL aggregates or deterministic Python, not LLM arithmetic. Report persistence is a controlled backend operation only when requested.

## Error handling
Typed errors, bounded retries for transient external failures, sanitized errors, explicit empty results and partial answers. No fabricated fallback data. A failed audit write must be surfaced according to security policy; block privileged actions when necessary. Never silently continue with owner credentials. Production scaling and multi-tenant isolation beyond user-owned application records are future work.
