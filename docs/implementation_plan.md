# Implementation plan for Codex

## Target structure (combine modules if useful; no empty files)
```text
SupplyChain-AI/
  AGENTS.md README.md requirements.txt .env.example .gitignore
  venv/                     # local only
  .streamlit/config.toml
  backend/
    main.py
    core/{config,security}.py
    agents/{orchestrator,state}.py
    agents/prompts/system_prompt.txt
    tools/{sql_tool,rag_tool,weather_tool,analytics_tool,risk_tool,report_tool}.py
    rag/{document_loader,chunking,embeddings,vector_store,retriever}.py
    database/{connection,repositories}.py
    guardrails/{input_validator,sql_validator,output_validator}.py
    api/{auth,chat,analytics,documents,reports,audit}.py
    services/{chat_service,audit_service,report_service}.py
    schemas/{chat,responses}.py
  frontend/
    app.py
    pages/                  # functional pages per ui_design
    components/ utils/ assets/styles.css
  data/raw/                  # existing CSV and data.txt
  data/policies/             # existing SOP only
  scripts/{setup_database,ingest_legacy_data,ingest_documents,verify_setup}.py
  sql/{01_create_schemas,02_create_tables,03_semantic_views,04_vector_setup,05_security_roles}.sql
  tests/ docs/
```
Add __init__.py where needed. No reference code dependency.

## Ordered milestones
1. Inspect CSV/SOP and local workspace; establish baseline facts and license/attribution note. Create root venv first, requirements, config and ignore rules; install and verify imports. Do not modify source data.
2. Implement migration SQL and ingestion scripts, read-only views and grants, vector extension and tables. Test SQL statically/offline; execute remotely only with authorized migration credentials. Document custom role and Auth provisioning.
3. FastAPI app, health, auth, typed schemas and repository layer. Dashboard APIs and real-data aggregates; check against CSV baseline. Streamlit overview and operational modules independent of AI.
4. RAG ingestion and retrieval, CPU embedding singleton, section metadata, content-hash idempotency. Test relevance and missing policy. Implement SQL validator/tool, weather, analytics, risk and report tools with typed contracts and mocks.
5. LangGraph single agent, system prompt on every turn, bounded calls/retries, durable chat history, evidence tracking and sanitized audit logging. Test dynamic tool routing with fake LLM; Groq integration opt-in.
6. Chat UI and streaming, admin knowledge base/audit, report download, error states, auth/ownership integration. No fake outputs. Check code paths and remove unused files/deps.
7. Run pytest, lint/compile as appropriate, offline tests and authorized live smoke tests. Record actual pass/fail/skipped and commands. Fix failures or report exact blockers; never claim completion of skipped tests. Update README and interview.md with actual design and measured results.

## API endpoints (target)
GET /health; POST /api/auth/login; POST /api/chat; POST /api/chat/stream; GET /api/chat/sessions; GET /api/chat/sessions/{id}/messages; GET /api/analytics/overview; GET /api/analytics/{module}; GET /api/documents; POST /api/documents/upload; DELETE /api/documents/{id}; POST /api/reports/generate; GET /api/reports; GET /api/reports/{id}; GET /api/audit/logs. Enforce auth except login and safe health; pagination, typed errors, verified scope. Adapt naming if necessary and document actual routes. Protect deletion and upload with admin permission. No operational mutation APIs.

## Definition of done
Runnable local app with user credentials; both services start with documented commands; all dashboard fields covered, all six tools functional, SOP citations and candidate rules accurate, read-only DB enforced, user isolation, no secrets/placeholders, reproducible tests, clear limitations. If credentials/network unavailable, deliver completed local code and offline tests with explicit unverified integration checklist. User authorizes remote setup separately. No invented results.
