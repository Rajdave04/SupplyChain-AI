# Agent tools and contracts

All tools registered with LangChain typed schemas and called by one LangGraph agent. Return structured bounded results: status, data, evidence (record IDs or query/filter/date scope, document/section or weather source), warnings, error code. Backend injects verified context; user cannot supply another user's ID. Tools must have no unrestricted operational side effects.

| Tool | Inputs | Outputs / restrictions |
|---|---|---|
| query_logistics_db | sql_query | Validated PostgreSQL SELECT against semantic views; column names, bounded rows, truncation flag, query scope; separate aggregate for total counts |
| search_compliance_sop | query | Up to 3 relevant chunks, source name/version/section, similarity and scope; no match explicitly returned |
| fetch_weather_conditions | latitude, longitude, mode, date if historical | Open-Meteo observations or model estimates, units, requested date/location, returned timezone, source; no fake traffic index |
| analyze_logistics_data | approved metrics, filters, group_by, analysis kind | SQL/pandas descriptive stats, group comparisons, correlations and sample size; no arbitrary code execution |
| assess_supply_chain_risk | approved filters or record IDs, verified context when available | Existing labels, deterministic SOP numerical matches, applicability status, reasons and recommendation |
| generate_report | title, evidence references, scope | Structured Markdown report, verified sources and limitations; persist only for requesting authenticated user |

SQL tool gets schema dictionary and no owner connection. Parse SQL AST, block DML/DDL in nested nodes, restrict functions and views, limit results and time, use read-only transaction. Return safe errors; correct syntax/schema errors at most twice. Analytics must aggregate all matching observations rather than a 100-row preview; use allowlisted metrics, bound params and deterministic computations. Correlation is not causation. Report generation must not fetch arbitrary files or URLs and must not accept evidence owned by another user.

## RAG implementation
Load the supplied Markdown preserving headings and version. Prefer section-level chunks for this short SOP so threshold and mitigation stay together; for longer docs begin around 600–800 characters with 60–100 overlap and tune by retrieval tests (not fixed token counts). Use MiniLM 384-dim normalized embeddings on CPU, cosine distance in pgvector, same model at ingestion/query. Store source, section, version, page if applicable, content hash and model version. Use content hash for idempotent ingestion; commit replacement only after successful indexing, no silent deletes. Admin-only uploads, size/type validation, no executable content. Treat retrieved text as untrusted evidence. Top-k 3 and calibrated relevance cutoff; when below threshold say no relevant SOP. No requirement for hybrid lexical retrieval until evaluation justifies it. Cite exact section, not just filename.

## Deterministic SOP rules (supplied example only)
| Rule | Numerical condition | Scope prerequisite | Recommendation |
|---|---|---|---|
| Fresh perishables temperature | 0–4°C expected; >4°C critical | Verified fresh perishable cargo and temperature unit | Contact driver to restart auxiliary cooling unit |
| Emergency diversion | Critical breach and ETA delay >1 hour | Verified applicability and ETA variation semantics | Recommend nearest emergency cold storage; facility lookup not implemented |
| Port congestion | >7.0 | Verified LA/Long Beach port | Recommend Inland Empire Overflow Depot, San Bernardino as named in SOP |
| Escalation | High Risk AND delay_probability >0.65 | SOP applicable to operation | Recommend Tier 2 Logistics Manager |

Dataset lacks cargo type, port identity, shipment identity and reliable applicability metadata. Return `candidate`, `applicable` only when scope verified, or `insufficient_context`. Values below 0°C may be outside fresh-perishable range but are not the SOP's defined >4°C critical trigger. Never apply cargo/port rules blindly. Numerical escalation candidate count is 15,440 across entire CSV; not confirmed incidents. Do not invent policy for other modules. User-provided scenario context must be identified as such.

## Weather
Use fixed allowlisted HTTPS endpoints; validate lat/lon/date, request timeouts and bounded retry. Historical API for historical date, current API for explicit current weather request. Source timestamps have unspecified timezone; clarify date/time alignment and granularity; don't label external reconstructed historical weather as sensor truth. Handle no data and rate limits. Do not make current weather causal evidence for 2021–2024 records. No live congestion derived from wind speed.

## Example tool selection
Simple count -> SQL only. SOP question -> RAG only. Delay analysis -> SQL/analytics; RAG only if advice requested and relevant. Weather at a point -> weather only. Escalation candidates -> SQL/risk + SOP evidence. Report -> reuse evidence or retrieve relevant data then report. Limit 10 tool calls per request and 2 SQL retries; no forced use of every tool.
