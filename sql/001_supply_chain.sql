-- Run once, transactionally, on an authorized dedicated Supabase project.
CREATE ROLE sc_view_owner NOLOGIN;
CREATE ROLE sc_app LOGIN;
CREATE ROLE sc_reader LOGIN;
CREATE ROLE sc_audit LOGIN;
GRANT sc_view_owner TO CURRENT_USER;
CREATE SCHEMA legacy;
CREATE SCHEMA semantic AUTHORIZATION sc_view_owner;
CREATE SCHEMA assistant;
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
REVOKE ALL ON SCHEMA legacy, semantic, assistant FROM PUBLIC;
-- PUBLIC privileges are additive. This affects all logins on the dedicated DB.
DO $block$ BEGIN
  EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
END $block$;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

CREATE TABLE legacy.tbl_supply_chain_raw (
    record_id bigint PRIMARY KEY,
    ts_obs timestamp without time zone NOT NULL,
    v_lat numeric NOT NULL,
    v_lon numeric NOT NULL,
    fl_cons_rt numeric NOT NULL,
    eta_var_hr numeric NOT NULL,
    trf_cng_lvl numeric NOT NULL,
    wh_inv_lvl numeric NOT NULL,
    load_unload_tm numeric NOT NULL,
    eq_avail_scr numeric NOT NULL,
    ord_fulfill_scr numeric NOT NULL,
    wth_sev_scr numeric NOT NULL,
    prt_cng_lvl numeric NOT NULL,
    shp_cst numeric NOT NULL,
    sup_rel_scr numeric NOT NULL,
    lead_tm_day numeric NOT NULL,
    hist_dmd numeric NOT NULL,
    iot_temp_val_c numeric NOT NULL,
    cgo_cond_cd numeric NOT NULL,
    rt_rsk_idx numeric NOT NULL,
    cust_clr_tm numeric NOT NULL,
    drv_bhv_scr numeric NOT NULL,
    ftg_mon_scr numeric NOT NULL,
    dsrpt_lik_scr numeric NOT NULL,
    delay_prob_dec numeric NOT NULL,
    risk_cls_txt text NOT NULL,
    del_tm_dev numeric NOT NULL
);
CREATE INDEX ON legacy.tbl_supply_chain_raw(ts_obs);
CREATE INDEX ON legacy.tbl_supply_chain_raw(risk_cls_txt);
CREATE TABLE legacy.import_manifest (
    singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
    checksum text NOT NULL, row_count integer NOT NULL, imported_at timestamptz DEFAULT now()
);
GRANT USAGE ON SCHEMA legacy TO sc_view_owner;
GRANT SELECT ON legacy.tbl_supply_chain_raw TO sc_view_owner;
SET LOCAL ROLE sc_view_owner;
CREATE VIEW semantic.vw_supply_chain AS
SELECT record_id,
       ts_obs AS timestamp,
       v_lat AS vehicle_gps_latitude,
       v_lon AS vehicle_gps_longitude,
       fl_cons_rt AS fuel_consumption_rate,
       eta_var_hr AS eta_variation_hours,
       trf_cng_lvl AS traffic_congestion_level,
       wh_inv_lvl AS warehouse_inventory_level,
       load_unload_tm AS loading_unloading_time,
       eq_avail_scr AS handling_equipment_availability,
       ord_fulfill_scr AS order_fulfillment_status,
       wth_sev_scr AS weather_condition_severity,
       prt_cng_lvl AS port_congestion_level,
       shp_cst AS shipping_costs,
       sup_rel_scr AS supplier_reliability_score,
       lead_tm_day AS lead_time_days,
       hist_dmd AS historical_demand,
       iot_temp_val_c AS iot_temperature,
       cgo_cond_cd AS cargo_condition_status,
       rt_rsk_idx AS route_risk_level,
       cust_clr_tm AS customs_clearance_time,
       drv_bhv_scr AS driver_behavior_score,
       ftg_mon_scr AS fatigue_monitoring_score,
       dsrpt_lik_scr AS disruption_likelihood_score,
       delay_prob_dec AS delay_probability,
       risk_cls_txt AS risk_classification,
       del_tm_dev AS delivery_time_deviation
FROM legacy.tbl_supply_chain_raw;
RESET ROLE;

CREATE TABLE assistant.profiles (
    user_id uuid PRIMARY KEY REFERENCES auth.users(id), role text NOT NULL CHECK(role IN ('admin','analyst'))
);
CREATE TABLE assistant.documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL, version text NOT NULL,
    content_hash text UNIQUE NOT NULL, mime_type text NOT NULL, model text NOT NULL,
    active boolean NOT NULL DEFAULT true, created_by uuid REFERENCES assistant.profiles,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ON assistant.documents(name) WHERE active;
CREATE TABLE assistant.document_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), document_id uuid NOT NULL REFERENCES assistant.documents ON DELETE CASCADE,
    chunk_index int NOT NULL, section text NOT NULL, page_number int, content text NOT NULL,
    embedding extensions.vector(384) NOT NULL, UNIQUE(document_id,chunk_index)
);
CREATE TABLE assistant.chat_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES assistant.profiles,
    title text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(id,user_id)
);
CREATE INDEX ON assistant.chat_sessions(user_id, updated_at DESC);
CREATE TABLE assistant.chat_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, session_id uuid NOT NULL REFERENCES assistant.chat_sessions,
    role text NOT NULL CHECK(role IN ('user','assistant')), content text NOT NULL,
    citations jsonb NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON assistant.chat_messages(session_id,id);
CREATE TABLE assistant.reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES assistant.profiles,
    session_id uuid NOT NULL, title text NOT NULL, body text NOT NULL, citations jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), FOREIGN KEY(session_id,user_id) REFERENCES assistant.chat_sessions(id,user_id)
);
CREATE TABLE assistant.agent_audit_logs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), request_id uuid NOT NULL, session_id uuid,
    user_id uuid, event text NOT NULL, tool_name text, summary jsonb NOT NULL,
    duration_ms int NOT NULL, status text NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON assistant.agent_audit_logs(created_at DESC);
CREATE TABLE assistant.schema_version (version text PRIMARY KEY);
REVOKE ALL ON ALL TABLES IN SCHEMA assistant, legacy, semantic FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA semantic TO sc_reader, sc_app;
GRANT SELECT ON semantic.vw_supply_chain TO sc_reader, sc_app;
GRANT USAGE ON SCHEMA assistant TO sc_app, sc_audit;
GRANT USAGE ON SCHEMA extensions TO sc_app;
GRANT SELECT ON assistant.profiles, assistant.agent_audit_logs TO sc_app;
GRANT SELECT, INSERT ON assistant.chat_sessions, assistant.chat_messages, assistant.reports TO sc_app;
GRANT UPDATE(updated_at) ON assistant.chat_sessions TO sc_app;
GRANT SELECT, INSERT, DELETE ON assistant.documents TO sc_app;
GRANT UPDATE(active) ON assistant.documents TO sc_app;
GRANT SELECT, INSERT ON assistant.document_chunks TO sc_app;
GRANT INSERT ON assistant.agent_audit_logs TO sc_audit;
ALTER ROLE sc_reader SET default_transaction_read_only = on;
ALTER ROLE sc_reader SET statement_timeout = '10s';
ALTER ROLE sc_reader SET search_path = pg_catalog, semantic;
