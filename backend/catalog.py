"""Source order is also the COPY column order. IDs describe observations only."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/dynamic_supply_chain_logistics_dataset.csv"
CSV_SHA256 = "9264db262d347ab3b7078fb612adc91e3043c6b33480b3b15dfba66303e75400"
SOP = ROOT / "data/policies/Cold_Chain_Incident_SOP_v2.md"
COLUMNS = {
    "timestamp": "ts_obs",
    "vehicle_gps_latitude": "v_lat",
    "vehicle_gps_longitude": "v_lon",
    "fuel_consumption_rate": "fl_cons_rt",
    "eta_variation_hours": "eta_var_hr",
    "traffic_congestion_level": "trf_cng_lvl",
    "warehouse_inventory_level": "wh_inv_lvl",
    "loading_unloading_time": "load_unload_tm",
    "handling_equipment_availability": "eq_avail_scr",
    "order_fulfillment_status": "ord_fulfill_scr",
    "weather_condition_severity": "wth_sev_scr",
    "port_congestion_level": "prt_cng_lvl",
    "shipping_costs": "shp_cst",
    "supplier_reliability_score": "sup_rel_scr",
    "lead_time_days": "lead_tm_day",
    "historical_demand": "hist_dmd",
    "iot_temperature": "iot_temp_val_c",
    "cargo_condition_status": "cgo_cond_cd",
    "route_risk_level": "rt_rsk_idx",
    "customs_clearance_time": "cust_clr_tm",
    "driver_behavior_score": "drv_bhv_scr",
    "fatigue_monitoring_score": "ftg_mon_scr",
    "disruption_likelihood_score": "dsrpt_lik_scr",
    "delay_probability": "delay_prob_dec",
    "risk_classification": "risk_cls_txt",
    "delivery_time_deviation": "del_tm_dev",
}
METRICS = tuple(k for k in COLUMNS if k not in ("timestamp", "risk_classification"))
RISKS = ("High Risk", "Moderate Risk", "Low Risk")
VIEW = "semantic.vw_supply_chain"
MODULES = {
    "overview": (
        "delay_probability",
        "order_fulfillment_status",
        "weather_condition_severity",
    ),
    "transportation": (
        "fuel_consumption_rate",
        "eta_variation_hours",
        "traffic_congestion_level",
        "route_risk_level",
    ),
    "warehouse": (
        "warehouse_inventory_level",
        "loading_unloading_time",
        "handling_equipment_availability",
        "order_fulfillment_status",
    ),
    "cargo": ("iot_temperature", "cargo_condition_status"),
    "driver": ("driver_behavior_score", "fatigue_monitoring_score"),
    "supplier": ("supplier_reliability_score", "lead_time_days", "historical_demand"),
    "delivery": (
        "eta_variation_hours",
        "delay_probability",
        "delivery_time_deviation",
        "order_fulfillment_status",
    ),
    "risk": (
        "route_risk_level",
        "disruption_likelihood_score",
        "delay_probability",
        "weather_condition_severity",
    ),
    "cost": ("shipping_costs", "fuel_consumption_rate"),
    "port": ("port_congestion_level", "customs_clearance_time"),
}
