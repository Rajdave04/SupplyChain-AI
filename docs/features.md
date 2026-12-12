# Functional requirements — MVP

## Objective and users
Dispatchers and logistics analysts can explore historical observations and ask questions without SQL knowledge. Admins manage SOP indexing and inspect audit logs. One Streamlit application combines a conventional dashboard (works independently of Groq) and AI assistant. This is a simulated legacy integration using the existing CSV only.

| Module | Functional requirements / data |
|---|---|
| Overview | Record count, date coverage, risk category counts, mean delay probability, trends; shared date/risk filters |
| Transportation | GPS observation map, fuel rate, ETA variation, traffic and route risk; no inferred journeys |
| Warehouse | Inventory level, loading/unloading time, equipment availability, fulfillment score |
| Cargo | Temperature distribution and cargo condition score; conditional SOP comparisons |
| Driver safety | Behavior and fatigue score distributions; no named driver or diagnosis |
| Supplier & demand | Reliability, lead time, historical demand; no supplier ranking by identity or forecast |
| Delivery | ETA variation, delay probability, delivery deviation, fulfillment score |
| Risk | Recorded risk labels, disruption likelihood, numerical SOP candidate counts |
| Cost | Shipping cost and fuel rate distributions/time comparisons; currency unknown |
| Port & customs | Port congestion score and customs clearance time; no inferred port identity |
| Weather | Historical severity score plus optional external weather for requested point/date |
| AI Assistant | Chat, follow-ups, dynamic tools, citations, structured results and observable traces |
| Knowledge base | Admin upload Markdown/TXT/text PDF, content hash, indexing status, retrieval test, authorized removal |
| Reports | Generate and save Markdown report with sources, filters and limitations; download report and permitted tabular CSV |
| Administration | Auth, user-scoped conversations, restricted audit viewer and service health |

## Acceptance rules
Every dashboard page uses real queried data and handles empty filters. Common filters affect metrics and charts consistently. Display units only when verified; report recorded scores rather than claiming percentages of events. Full dataset aggregates, not aggregates of truncated preview rows. For large result sets return paginated tables and bounded chart samples with labels. Each record gets a technical ID for citation, not a shipment ID. AI must cite evidence and explicitly flag missing context, unsupported requests and unavailable tools. Reports are recommendations only; no operational changes.

## Out of scope
New synthetic datasets/SOPs, live vehicle tracking, notifications, routing, automated approvals/actions, ML training, multi-agent architecture, Docker and unsupported entity-specific analytics. No live traffic or port data from weather API. Reference scripts are inspiration only.
