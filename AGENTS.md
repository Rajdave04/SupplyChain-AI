# Codex operating instructions — SupplyChain AI

Read README.md and every file in docs/ before implementation. The uploaded CSV and SOP are the only operational source data for version 1. Reference repository code is inspiration, not a dependency or specification. This is a greenfield implementation of a simulated legacy system modernization, not a production deployment.

## Non-negotiable constraints
- Build a full supply chain analytics application, not a cold-chain-only assistant. Preserve all 26 CSV columns and original values. No fabricated shipments, vehicles, suppliers, ports, sensor streams, policies or performance results.
- Streamlit frontend; FastAPI backend; one LangGraph ReAct agent; Groq tool-capable LLM; local CPU MiniLM embeddings; Supabase PostgreSQL via connection strings and pgvector. Open-Meteo for weather. No Docker, React, Node, Pinecone, FAISS or model training.
- Create root `venv` first (prefer Python 3.11); use its interpreter for every install/test. Create requirements.txt, .env.example and .gitignore; pin compatible tested dependencies. Never commit venv, .env, tokens or passwords.
- Frontend calls backend APIs; no privileged database connection or LLM credentials in UI. Supabase Auth may use its API; structured and vector data use native PostgreSQL connections.
- SQL agent uses a dedicated restricted role, never the owner. SQLGlot AST checks, one read-only statement, allowed views/functions, row/time limits and database-side enforcement. No automatic writes to business data. Separate audit writer.
- All user-specific operations require backend authorization; user identity comes from verified token, not request body. Document upload and audit access are admin-only. Protect logs and sanitize errors. No private reasoning traces; show observable tool calls and results only.
- No placeholder widgets, fake KPI values or silent failures. Keep implementation compact and modular. Use existing code if working, avoid unrelated changes. Do not create empty scaffolding.

## Execution protocol
Inspect inputs and existing files; create a task checklist; implement in the order in docs/implementation_plan.md. Run offline tests without credentials and live integration tests only when credentials are supplied and authorized. If absent, finish code and report exact setup steps; do not invent success. Never drop or overwrite existing remote data or change remote privileges beyond explicitly authorized setup. Use idempotent, reviewable migrations; separate migration credentials from runtime roles. Routine local development decisions are delegated; ask before destructive or unrelated remote operations. Update README and interview.md to reflect actual verified implementation and measured results only. Final report must list files, commands, tests, blockers and known limitations.
