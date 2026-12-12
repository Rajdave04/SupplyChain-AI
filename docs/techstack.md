# Technology stack and configuration

| Layer | Selected technology | Rationale |
|---|---|---|
| Runtime | Python 3.11 preferred; root venv | Compatibility and simple local setup |
| UI | Streamlit, Plotly, PyDeck | Python dashboard and chat |
| API | FastAPI, Uvicorn, Pydantic, HTTPX | Separation, typed contracts, external calls |
| Agent | LangGraph, LangChain Core, langchain-groq | Single tool-calling ReAct loop |
| LLM | Groq API; configurable tool-capable model | Hosted inference; no GPU |
| Embeddings | sentence-transformers/all-MiniLM-L6-v2 | CPU, 384 dimensions |
| RAG | Section splitting, pgvector cosine search | Single persistent database |
| DB | Supabase PostgreSQL, SQLAlchemy, psycopg[binary] | Native SQL via connection strings |
| Auth | Supabase Auth | Verified user identity; REST only for Auth |
| Analytics | pandas, numpy | Deterministic calculations |
| Security | SQLGlot, PostgreSQL grants/RLS where applicable | Defense in depth |
| Tests | pytest, pytest-asyncio if needed | Offline and opt-in live tests |

Use pypdf for text PDF ingestion, python-dotenv or pydantic-settings for configuration, pgvector adapter if used. Add python-multipart only if multipart upload is implemented. Pin compatible versions after installation/tests; avoid duplicate wrappers and unused packages. No Docker, Node.js, React, FAISS or Pinecone.

## Environment contract (.env.example to be generated)
```dotenv
APP_ENV=development
BACKEND_URL=http://localhost:8000
GROQ_API_KEY=
GROQ_MODEL=
DATABASE_URL=
AGENT_READONLY_DATABASE_URL=
MIGRATION_DATABASE_URL=
AUDIT_DATABASE_URL=
SUPABASE_URL=
SUPABASE_PUBLISHABLE_KEY=
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
EMBEDDING_DIMENSION=384
RAG_TOP_K=3
WEATHER_API_URL=https://api.open-meteo.com/v1/forecast
HISTORICAL_WEATHER_API_URL=https://archive-api.open-meteo.com/v1/archive
MAX_TOOL_CALLS=10
MAX_SQL_RETRIES=2
MAX_SQL_ROWS=100
SQL_TIMEOUT_SECONDS=10
MAX_INPUT_LENGTH=4000
LOG_LEVEL=INFO
```
DATABASE_URL is restricted application runtime, not migration owner. AUDIT_DATABASE_URL is insert-only runtime connection. Use explicit PostgreSQL dialect `postgresql+psycopg://`; escape passwords correctly and require TLS, prefer certificate verification where configured. Migration URL only needed during setup. Supabase publishable key + URL for Auth, no service secret unless separately justified. Groq console https://console.groq.com/keys; Supabase https://supabase.com/dashboard; Open-Meteo https://open-meteo.com/. Check current model availability and service terms/limits at implementation; no guarantee of free usage. Local MiniLM needs initial weight download; map tiles may need network and attribution; do not require a paid map API. Avoid exposing any private configuration to UI, tool output or logs.
