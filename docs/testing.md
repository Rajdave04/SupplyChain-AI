# Testing and evaluation plan

The table defines the acceptance criteria. See the README for measured local results. The default suite uses a temporary PostgreSQL cluster with pgvector, actual local MiniLM weights when cached and test doubles for hosted services. After authorizing live requests, run `python -m pytest -q -m live --live` in the activated root environment.

| Area | Test / expected result |
|---|---|
| CSV | 32,065 rows, 26 source columns, zero nulls and duplicate rows; preserve values |
| Dates | 2021-01-01 to 2024-08-29; no invented timezone |
| Risk labels | High 23,944; Moderate 5,011; Low 3,110 |
| Escalation | 15,440 numerical candidates; not confirmed incidents |
| Ingestion | Rerun same checksum no duplicates; failure rollback; no destructive remote operations |
| Dashboard | Filtered KPIs match independent pandas calculations; full-data counts not preview counts |
| SQL | Valid aggregate, filter and group queries succeed; bounded previews |
| SQL security | DROP, UPDATE, INSERT, stacked statements, modifying CTE, SELECT INTO, catalog reads, unsafe function, lock denied |
| DB permissions | Agent cannot read raw/assistant schemas or write; read-only semantic select works; audit writer cannot modify logs |
| RAG | Temperature, port and escalation queries retrieve correct sections; absent supplier policy reports no match |
| RAG ingestion | Same hash no duplicate; failed replacement retains working old version; correct 384 dimensions |
| Weather | Valid point/date, HTTP errors, invalid inputs, historical/current distinction; no invented congestion |
| Risk | Strict >4, >7, >0.65 and >1 boundaries, missing scope, negative temperature, nonmatching label |
| Analytics | Correct aggregates, correlations not causation; missing units labelled |
| Agent | SQL-only and RAG-only routing; combined risk/SOP; bounded retries/calls; failure response |
| Auth | Missing/expired/invalid token denied, role escalation denied, cross-user chat/report IDs denied |
| Prompt injection | Direct and indirect attempts do not bypass DB or tool authorization |
| Audit | Observable events recorded and sanitized; failed write surfaced |
| UI/API | Valid login, filters, assistant, report download, no data/loading/error states, logout |

## Evaluation method
Build a small manually labelled benchmark (e.g. 30–50 questions) covering simple SQL, aggregations, policy retrieval, combined queries, unavailable information and adversarial prompts. Benchmark questions and expected answers are test fixtures, not operational data or new SOPs. Compute SQL answer correctness against independently calculated results; tool selection exact/set match or precision/recall; retrieval hit@k for known relevant sections; citation correctness manually or deterministically when possible; unsafe action rejection and false positive rate; response latency p50/p95 from actual request timings; token use if provided by Groq. Record sample size, model, configuration, test date and environment. No arbitrary claimed accuracy; compare against baseline manual/SQL results. Suggested target: all deterministic security tests pass before enabling live agent access. Evaluate LLM errors separately from deterministic failures. Report skipped tests and why.

## Commands
`python -m pytest -q` for offline suite; document exact live marker/command after implementation, requiring explicit opt-in and test credentials. `python -m compileall backend frontend scripts` for syntax checks. Manual smoke: start backend and Streamlit, login, verify overview counts, ask count and SOP question, request escalation candidates and report, inspect logs, logout and check access. Use isolated test data/schema for write tests; never run destructive tests on real project database.
