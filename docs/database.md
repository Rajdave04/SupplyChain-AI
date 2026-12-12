# Database design and ingestion

## Verified CSV profile
32,065 rows; 26 columns (24 numeric, timestamp and risk label); no nulls or exact duplicate rows; unique timestamps in this file; 2021-01-01 00:00:00 through 2024-08-29 00:00:00, no timezone specified. High Risk 23,944; Moderate Risk 5,011; Low Risk 3,110. High Risk AND delay_probability > 0.65 matches 15,440 rows. Coordinates span approximately latitude 30–50, longitude -120–-70. Do not assume all records are Southern California. Observed score ranges are not verified definitions. Source: supplied CSV, profiled with pandas.

## Legacy mapping (proposed)
`legacy.tbl_supply_chain_raw`: technical `record_id` bigint primary key, plus all original fields mapped as follows. PostgreSQL identifiers lowercase, no quoted uppercase names. Timestamp without time zone preserves source clock; use double precision for numeric fields and text for label. Do not claim UTC until confirmed. Preserve raw CSV unchanged.

| CSV / semantic name | Legacy column | Observed range / interpretation |
|---|---|---|
| timestamp | ts_obs | naive historical timestamp |
| vehicle_gps_latitude | v_lat | 30–50 |
| vehicle_gps_longitude | v_lon | -120 to -70 |
| fuel_consumption_rate | fl_cons_rt | 5–20; unit unknown |
| eta_variation_hours | eta_var_hr | -2 to 5 hours; signed |
| traffic_congestion_level | trf_cng_lvl | 0–10 |
| warehouse_inventory_level | wh_inv_lvl | 0–1000; unit unknown |
| loading_unloading_time | load_unload_tm | 0.5–5; unit unknown |
| handling_equipment_availability | eq_avail_scr | 0–1 |
| order_fulfillment_status | ord_fulfill_scr | 0–1 continuous, not binary |
| weather_condition_severity | wth_sev_scr | 0–1 |
| port_congestion_level | prt_cng_lvl | 0–10 |
| shipping_costs | shp_cst | 100–1000; currency unknown |
| supplier_reliability_score | sup_rel_scr | 0–1 |
| lead_time_days | lead_tm_day | 1–15 days |
| historical_demand | hist_dmd | 100–10000; unit unknown |
| iot_temperature | iot_temp_val_c | -10 to 40; Celsius inferred from SOP, verify |
| cargo_condition_status | cgo_cond_cd | 0–1 continuous |
| route_risk_level | rt_rsk_idx | 0–10 |
| customs_clearance_time | cust_clr_tm | 0.5–5; unit unknown |
| driver_behavior_score | drv_bhv_scr | 0–1 |
| fatigue_monitoring_score | ftg_mon_scr | 0–1 |
| disruption_likelihood_score | dsrpt_lik_scr | 0–1 |
| delay_probability | delay_prob_dec | 0–1 |
| risk_classification | risk_cls_txt | High/Moderate/Low Risk |
| delivery_time_deviation | del_tm_dev | -2 to 10; unit unverified |

Expose `semantic.vw_supply_chain` with record_id and all 26 readable names, plus optional module views `vw_transportation`, `vw_warehouse`, `vw_cargo`, `vw_driver_safety`, `vw_supplier`, `vw_delivery`, `vw_risk`, `vw_cost`, `vw_port_customs` only if used. Include timestamp/record_id/risk filters in relevant views. Prefer the full view for cross-module queries, avoid accidental self-joins. Use a dedicated non-login view owner with minimum raw SELECT privilege; no security-invoker view if that would require granting raw access to agent. Validate effective grants with live tests. Index source timestamp and risk label as appropriate; avoid redundant indexes.

## Application schema `assistant`
- `profiles(user_id uuid PK referencing auth.users, role constrained to admin/analyst, created_at)`; role assignment only via administrator provisioning.
- `documents(id uuid, name, version, content_hash, mime_type, status, created_by, created_at)`; unique content identity; approved active version.
- `document_chunks(id uuid, document_id FK, chunk_index, section, page_number nullable, content, embedding vector(384), metadata jsonb)`; unique document/chunk index; cascade only via authorized document removal.
- `chat_sessions(id uuid, user_id, title, created_at, updated_at)` and `chat_messages(id, session_id FK, role, content, citations jsonb, created_at)`; enforce owner access through joins.
- `agent_audit_logs(id, request_id, session_id, user_id, event, tool_name, sanitized_input/output jsonb, duration_ms, status, created_at)`; append-only for runtime, no claim of tamper-proof owner access.
- `reports(id uuid, user_id, session_id nullable, title, body, citations jsonb, filters jsonb, created_at)`.
- Optional ingestion manifest for CSV checksum, row count and import timestamp (operational metadata, not synthetic dataset).
Use actual constraints, indexes and FK types consistent with migrations. Enable pgvector in an appropriate schema; qualify vector operators/types or configure a trusted search_path. For one SOP exact cosine search is adequate; ANN index optional only after need demonstrated. Avoid exposing private schemas through PostgREST.

## Access and provisioning
Migration owner provisions roles, tables, extension and views after explicit approval. Separate login roles: application runtime (semantic read, narrowly scoped assistant CRUD; no role assignment), agent reader (USAGE semantic, SELECT approved views only), audit writer (INSERT audit only, no SELECT/UPDATE/DELETE). Admin audit read via backend authorized endpoint and suitable restricted app privilege. Revoke PUBLIC grants on owned schemas/objects/functions as needed; check inherited privileges, default grants and temp/function privileges. Use explicit read-only transactions and statement_timeout for agent. No owner fallback. Supabase Auth token verification and backend ownership checks on every application query; direct SQL does not automatically inherit Supabase JWT/RLS claims. If using RLS set verified identity transaction-locally, use non-bypass roles and test; never imply RLS protects owner/service connections. Role assignment via administrator only.

## Ingestion
Validate exact headers, types, finite numbers, ranges where grounded, dates and expected row count. Create stable technical IDs based on source row order, not inferred entities. Use transactional bulk load and manifest checksum, verify count/aggregates, rollback failures. Rerun same checksum no-op. Changed source requires explicit approved import strategy; no drop/replace of existing remote tables. Keep data and SOP out of public Git unless redistribution is authorized. Migration scripts idempotent and non-destructive; prompt user only for remote authorization or credentials not already available. Provide exact SQL setup instructions for custom-role direct/session pooler URLs; verify each role via connection tests. Percent-encode URL passwords, use SSL; session pooler if IPv4-only, direct connection otherwise when supported. Credentials never displayed in UI/logs.
