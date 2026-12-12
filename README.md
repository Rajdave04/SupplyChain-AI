# SupplyChain AI

SupplyChain AI combines a Streamlit dashboard for historical logistics observations with a FastAPI service and one LangGraph tool-calling assistant. Analysts can investigate transportation, inventory, cargo conditions, driver indicators, suppliers, demand, delivery, costs, risk, ports and customs. Admins can manage indexed policies and inspect audit events. The dashboard and CSV export work independently of Groq.

The configured Supabase project contains the 32,065 source observations and the four indexed chunks of the supplied SOP. The migration account and three runtime roles connected through the same session pooler over TLS. Live checks covered grants, the semantic view, the vector operator, a rolled-back audit insert, Groq tool calling and Open-Meteo. The Auth service accepted the publishable key and the application role resolved the confirmed user's admin profile. Interactive sign-in requires the account holder.

## Source and scope

| Supplied CSV measurement | Verified value |
|---|---:|
| Observations × source columns | 32,065 × 26 |
| Empty source fields / duplicate rows | 0 / 0 |
| Historical dates | 2021-01-01 through 2024-08-29 |
| High / Moderate / Low Risk | 23,944 / 5,011 / 3,110 |
| High Risk with delay probability strictly above 0.65 | 15,440 candidates |

The unchanged CSV lives in `data/raw/`. Source row order supplies a technical `record_id`. PostgreSQL stores exact decimal values, text labels and timestamps without a time zone. The source does not identify shipments, drivers, suppliers, cargo types or ports. Currency, several other units and the original time zone are unspecified. Review redistribution rights before publishing the dataset. [Dataset attribution](https://www.kaggle.com/datasets/datasetengineer/logistics-and-supply-chain-dataset)

The supplied internal Southern California SOP v2.4, effective January 2021, provides three operational sections. Its numerical rules return candidates with scope prerequisites and conditional recommendations. Publication requires the source owner's permission. Only its reviewed content hash enables the deterministic policy rules. The repository and video mentioned in the original brief informed the project concept. [Reference repository](https://github.com/nimowhyca/cold-chain-logistics-FDE-Project) · [Reference walkthrough](https://www.youtube.com/watch?v=FSZhPDzESPU&t=1518s)

## Local setup on Windows

The verified environment is 64-bit CPython 3.11.15. Run the following from the project root on a **fresh checkout**. The existing workspace already has its `venv`, dependencies, cached MiniLM snapshot and ignored `.env` template. Fill in the credentials in `.env` only. Restore the two original source files at their supplied paths if moving the project.

```powershell
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

This workspace used `uv venv --python 3.11 --seed venv` to obtain Python 3.11. All application and test commands use the root environment. The first embedding initialization downloads the pinned model snapshot from Hugging Face. Run this once while online to prepare the offline retrieval test.

```powershell
.\venv\Scripts\python.exe -c "from backend.rag import encode; import json; print(len(json.loads(encode(['policy retrieval'])[0])))"
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m compileall -q backend frontend scripts tests
.\venv\Scripts\python.exe -m ruff check backend frontend scripts tests
```

The preparation command should print `384`. The default suite uses a temporary PostgreSQL instance bundled with the test dependency `pgserver`. It creates its own roles and a small Auth schema in that cluster. Hosted login, weather and model calls use test doubles. Tests never use a configured remote database by default. The retrieval check skips when the pinned model weights are absent.

## Provision a dedicated Supabase project

**Current workspace** — The initial migration, role configuration, CSV import, SOP indexing and admin profile setup are complete. Use the startup commands below to restart the services. To recheck runtime access independently of ingestion, run the following from the project root.

```powershell
.\venv\Scripts\python.exe -m scripts.verify_setup --permissions-only
```

### One-time setup for a new project

1. Create or designate an **empty, dedicated** Supabase project and authorize setup for that target. Review `scripts/setup_database.py` and `sql/001_supply_chain.sql`. The runner preserves existing logins’ effective temporary-table access before the migration revokes that privilege from PUBLIC. Future logins that need it require a grant. The migration also revokes PUBLIC create privilege on the public schema. It creates application roles, schemas, tables, a semantic view and pgvector in `extensions`. Keep the three project schemas outside the Data API's exposed schemas.
2. Copy the direct PostgreSQL connection details from the project's Connect dialog. Use **session pooling** on port 5432 if the direct IPv6 endpoint is unreachable. The direct username is the role name. With the session pooler, use `ROLE.PROJECT_REF` and the exact pooler hostname shown by Supabase. Replace example fields, percent-encode passwords and use the `postgresql+psycopg` driver. Use `sslmode=verify-full` with a trusted root certificate when configured. The backend also accepts `require` and `verify-ca`. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)
3. Set **only** `MIGRATION_DATABASE_URL` to the setup owner's URL in the ignored local `.env`. A direct URL has the form `postgresql+psycopg://postgres:ENCODED_PASSWORD@db.PROJECT_REF.supabase.co:5432/postgres?sslmode=require`. After authorizing that database, run the migration.

```powershell
.\venv\Scripts\python.exe -m scripts.setup_database
```

4. Set independent passwords for the new login roles. With the PostgreSQL client tools installed, connect as the setup owner using the hostname from the Connect dialog. For a session pooler, substitute the pooler host and owner username. Enter passwords at the prompts.

```powershell
$env:PGSSLMODE = 'require'
psql -h db.PROJECT_REF.supabase.co -p 5432 -U postgres -d postgres -W
```

```text
\password sc_app
\password sc_reader
\password sc_audit
\q
```

5. Fill the following settings locally. Use the same host, database, TLS settings and connection mode for the runtime URLs.

| Setting | Intended identity or value |
|---|---|
| `DATABASE_URL` | `sc_app` for dashboard reads, profiles, chat, reports and document management |
| `AGENT_READONLY_DATABASE_URL` | `sc_reader` for queries on `semantic.vw_supply_chain` |
| `AUDIT_DATABASE_URL` | `sc_audit` for append-only runtime audit inserts |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` | Project URL and publishable key for the Auth API |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq key and a tool-capable model enabled on your account. The default is `openai/gpt-oss-20b`, verified with the six registered tools and a policy retrieval request. [Groq models](https://console.groq.com/docs/models) |
| `EMBEDDING_MODEL`, `RAG_MIN_SIMILARITY` | Pinned MiniLM family and cosine similarity threshold, default 0.35 |
| `MAX_TOOL_CALLS`, `MAX_SQL_RETRIES`, `MAX_SQL_ROWS`, `SQL_TIMEOUT_SECONDS` | Bounded by server ceilings of 10, 2, 100 and 10, respectively |
| `APP_ENV` | Interactive FastAPI docs are enabled in development |

6. In Supabase **Authentication → Users**, create and confirm each email/password user. Copy each user's UUID. As the setup owner in the SQL Editor, substitute the actual UUID and intended role in the statement below. Repeat per user. A verified Auth account needs a profile to access the application. Role assignment belongs to the administrator.

```sql
INSERT INTO assistant.profiles(user_id, role)
VALUES ('REPLACE_WITH_AUTH_USER_UUID'::uuid, 'analyst')
ON CONFLICT (user_id) DO NOTHING;
```

Use `'admin'` for an authorized document/audit administrator. Native database sessions do not inherit Supabase Auth claims. FastAPI validates the bearer token with the Auth server, reads the profile and enforces ownership on conversation, evidence and report queries. [Supabase Auth user verification](https://supabase.com/docs/reference/python/auth-getuser)

7. Load the two supplied inputs and verify the target. CSV import requires the migration identity. SOP indexing uses the application identity. Remove `MIGRATION_DATABASE_URL` from the runtime environment after setup. The running services use the three restricted roles.

```powershell
.\venv\Scripts\python.exe -m scripts.ingest_legacy_data
.\venv\Scripts\python.exe -m scripts.ingest_documents
.\venv\Scripts\python.exe -m scripts.verify_setup
```

The migration runner checks its stored revision under a transaction lock. Repeating the original migration or CSV checksum is safe. A conflicting schema, changed migration or pre-existing conflicting import stops the operation. The importer sets a 15-minute statement timeout locally for the CSV upload to allow for slow transfers through the session pooler. It verifies counts before commit. The SQL agent keeps its 10-second limit. Document indexing swaps active versions transactionally, retains archived metadata/chunks and deduplicates hashes. Verify setup checks runtime identities, effective project grants, CSV baseline and the reviewed SOP index.

## Start the application

Run these in separate PowerShell terminals from the project root.

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
$env:BACKEND_URL = 'http://127.0.0.1:8000'
.\venv\Scripts\python.exe -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```

Open [the dashboard](http://localhost:8501) and sign in. The frontend reads its backend address from the UI process environment. It never needs database or Groq configuration. [API health](http://localhost:8000/health) reports process liveness. [Development API docs](http://localhost:8000/docs) lists the HTTP routes and schemas.

## Application behavior

- **Dashboard** — Date and risk filters apply to full-scope counts, means, trends and distributions. Sort and paginate observation records, then prepare a CSV of the entire filtered population. The map displays up to 1,200 repeatably sampled points. A weather request uses an explicit point and either a historical day or current conditions. Historical estimates have their own source timezone. The fixed public Open-Meteo endpoints are subject to service terms and limits. [Historical weather](https://open-meteo.com/en/docs/historical-weather-api) · [Open-Meteo terms](https://open-meteo.com/en/terms)
- **Assistant** — A single LangGraph graph binds six typed tools to Groq. SQLGlot's positive grammar accepts a single approved-view SELECT. The reader uses a read-only transaction, statement timeout and bounded output. Analytics aggregate the full filtered population. Session locks serialize writes, and bounded conversation history supplies follow-up context. NDJSON events expose tool names, status, duration and the validated final answer. Evidence references and simple numeric checks constrain output. Semantic correctness still requires review.
- **Reports** — Select conversation evidence in Reports or authorize report creation for an individual chat turn. The backend resolves evidence under the verified user and session and generates downloadable Markdown. Administrators have the same ownership checks on private history as analysts.
- **Knowledge base and audit** — Admins can index Markdown, UTF-8 text and text PDFs up to 2 MiB, preview chunks, test retrieval and explicitly remove an indexed version. Exact cosine search returns at most three qualifying sections with source, version, hash and page/heading. Audit events retain event metadata and evidence identifiers. Runtime roles cannot update or delete audit records. An owner can maintain the database and must set an appropriate audit retention period. Prompt contents, tokens and internal reasoning are excluded from audit payloads.

## Source map

| Files | Responsibility |
|---|---|
| `backend/main.py`, `api.py`, `security.py`, `models.py`, `config.py` | API, Auth verification, access checks, request limits and typed contracts |
| `backend/catalog.py`, `db.py`, `analytics.py`, `sql_reader.py` | Source mapping, role validation, dashboard statistics and SQL grammar |
| `backend/rag.py`, `weather.py`, `risk.py`, `tools.py` | Policy indexing/retrieval, fixed weather endpoints, scoped rule calculations and tool registration |
| `backend/agent.py`, `backend/agents/prompts/system_prompt.txt`, `backend/store.py` | Agent loop, system instructions, user-owned persistence and audit events |
| `frontend/app.py`, `client.py`, `dashboard.py`, `workspace.py`, `.streamlit/config.toml` | Authenticated navigation, API client, dashboards, assistant and administrative views |
| `sql/001_supply_chain.sql`, `scripts/` | Reviewed migration, loaders, setup verification and opt-in evaluation |
| `tests/`, `pytest.ini`, `requirements.txt`, `.env.example`, `.gitignore` | Reproducible local setup and evaluation |

## Verification and limitations

On 12 December 2026, the default suite on Windows with CPython 3.11.15 finished with **65 passed and 4 opt-in checks skipped**. Those four checks passed in a separate live run covering hosted data verification, retrieval from the hosted index, Open-Meteo and Groq tool calling. Both runs had zero failures and one Starlette/AnyIO deprecation warning each. Compilation, imports, dependency consistency and Ruff checks passed. Local smoke checks started both servers on loopback, read their health endpoints and loaded the sign-in form in Chrome at 390 and 1,440 pixels wide. Streamlit tests used a simulated Auth service and the disposable PostgreSQL instance for authenticated views.

The normalized SHA-256 digest of the hosted view matched the local CSV across all 26 source columns in row order. The dashboard, SQL reader and risk service agreed on 15,440 numerical escalation candidates. The hosted MiniLM index returned the correct section first for six questions and zero matches for both absent-policy questions. A live Groq count request selected the SQL tool and returned 32,065 with a validated evidence reference.

The Python suite checks all 32,065 rows against the CSV using exact decimal comparisons, filtered aggregates against pandas, active-role restrictions, cross-user denial, retry caps, audit failures, request handling and the Streamlit UI. The local MiniLM evaluation has six in-scope questions and two absent-policy questions. All six retrieved the expected section first (top similarities 0.453–0.645). Both unrelated questions fell below 0.35 (0.286 and 0.158). This is a small test of the supplied policy.

After authorizing external requests and configuring the project, use the following commands. The benchmark makes 30 model requests and runs bounded read-only SQL for five labelled scalar questions. It prints measured first-tool matches, SQL matches, failures, latency and token usage. These results have not been measured on hosted services here.

```powershell
.\venv\Scripts\python.exe -m pytest -q -m live --live
.\venv\Scripts\python.exe -m scripts.evaluate_agent --live
```

Interactive sign-in and service quotas remain deployment-specific checks. Model/tool requests may send selected observations or retrieved internal SOP excerpts to Groq. Process-local rate/concurrency limits target a single backend instance. The graph checks its time budget between calls, and an in-flight provider call can finish later. The application provides human-reviewed recommendations. It has no vehicle control, shipment tracking, policy-scope verification, forecasts or autonomous operational writes.
