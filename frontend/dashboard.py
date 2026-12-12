from datetime import date
from math import ceil

import pandas as pd
import plotly.express as px
import pydeck as pdk
import streamlit as st
from client import api

PAGES = {
    "overview": "Overview",
    "transportation": "Transportation",
    "warehouse": "Warehouse & inventory",
    "cargo": "Cargo monitoring",
    "driver": "Driver safety",
    "supplier": "Supplier & demand",
    "delivery": "Delivery performance",
    "risk": "Risk & disruptions",
    "cost": "Cost analysis",
    "port": "Port & customs",
}
CLASS_COLORS = {
    "High Risk": "#EF4444",
    "Moderate Risk": "#F59E0B",
    "Low Risk": "#10B981",
}
LABELS = {
    "shipping_costs": "Shipping costs (currency unspecified)",
    "eta_variation_hours": "ETA variation (hours)",
    "lead_time_days": "Lead time (days)",
    "order_fulfillment_status": "Fulfillment score",
    "iot_temperature": "IoT temperature (source unit unverified)",
    "cargo_condition_status": "Cargo condition score",
    "delivery_time_deviation": "Delivery deviation (unit unspecified)",
}


def label(name):
    return LABELS.get(name, name.replace("_", " ").capitalize())


def show(module):
    st.title(PAGES[module])
    st.caption(
        "Historical observations · Source timestamps have no specified time zone"
    )
    with st.sidebar:
        st.subheader("Observation filters")
        if st.button("Reset filters"):
            for key in ("period", "risk_filter", "saved_period", "saved_risk"):
                st.session_state.pop(key, None)
        # Streamlit discards widget-specific state when changing pages.
        period = st.date_input(
            "Date range",
            value=st.session_state.get(
                "saved_period", (date(2021, 1, 1), date(2024, 8, 29))
            ),
            key="period",
        )
        classes = ["All classifications", *CLASS_COLORS]
        risk = st.selectbox(
            "Risk classification",
            classes,
            index=classes.index(st.session_state.get("saved_risk", classes[0])),
            key="risk_filter",
        )
    if not period or len(period) != 2:
        st.info("Choose an end date to apply the range.")
        return
    st.session_state.update(saved_period=period, saved_risk=risk)
    params = dict(start=period[0].isoformat(), end=period[1].isoformat())
    if risk != "All classifications":
        params["risk"] = risk
    key = f"{module}-{period}-{risk}"
    page_key = key + "-page"
    params.update(
        page=st.session_state.get(page_key, 1),
        sort=st.session_state.get(module + "-sort", "record_id"),
        descending=st.session_state.get(module + "-desc", False),
    )
    selected_metric = st.session_state.get(module + "-metric")
    if selected_metric:
        params["distribution"] = selected_metric
    with st.spinner("Loading observations…"):
        data = api("GET", "/api/analytics/" + module, params=params)
    k = data["kpis"]
    for col, name, value in zip(
        st.columns(4),
        (
            "Observations",
            "High risk",
            "Mean delay probability",
            "Mean fulfillment score",
        ),
        (
            f"{k['observations']:,}",
            f"{k['high_risk']:,}",
            f"{k['mean_delay']:.3f}" if k["mean_delay"] is not None else "—",
            f"{k['mean_fulfillment']:.3f}"
            if k["mean_fulfillment"] is not None
            else "—",
        ),
    ):
        col.metric(name, value, border=True)
    if not k["observations"]:
        st.info("No observations match these filters.")
        return
    st.caption(f"Observation coverage · {k['first'][:10]} to {k['last'][:10]}")
    if module == "risk":
        st.metric("Numerical escalation candidates", f"{k['escalation_candidates']:,}")
        st.caption(
            "High Risk with recorded delay probability above 0.65. SOP scope requires human verification."
        )
    if module == "cargo":
        st.subheader("Conditional temperature comparison")
        st.write(
            f"{k['above_four']:,} readings exceed 4. Of these, {k['diversion_candidates']:,} also have ETA variation above 1 hour."
        )
        st.caption(
            "SOP v2.4 §1 applies to fresh perishables measured in °C. Verify cargo, units and ETA delay semantics before using these candidate counts."
        )
    st.selectbox(
        "Operational indicator",
        data["metrics"],
        format_func=label,
        key=module + "-metric",
    )
    metric = data["metric"]
    left, right = st.columns([2, 1])
    ts = pd.DataFrame(data["trends"])
    left.plotly_chart(
        px.line(
            ts,
            x="day",
            y=metric,
            title="Daily mean",
            labels={"day": "Observation date", metric: label(metric)},
        ),
        width="stretch",
    )
    right.plotly_chart(
        px.bar(
            data["risks"],
            x="risk_classification",
            y="observations",
            title="Risk classifications",
            color="risk_classification",
            color_discrete_map=CLASS_COLORS,
            text_auto=",",
            labels={
                "risk_classification": "Recorded class",
                "observations": "Observations",
            },
        ).update_layout(showlegend=False),
        width="stretch",
    )
    bins = pd.DataFrame(data["distribution"])
    bins["interval"] = [f"{a:.3g} – {b:.3g}" for a, b in zip(bins.low, bins.high)]
    st.plotly_chart(
        px.bar(
            bins,
            x="interval",
            y="observations",
            title=label(metric) + " distribution",
            labels={"interval": "Observed bin range", "observations": "Observations"},
        ),
        width="stretch",
    )
    if data["points"]:
        pts = pd.DataFrame(data["points"])
        st.subheader("GPS observations")
        st.caption(
            f"{len(pts):,} deterministically sampled points in the selected scope."
        )
        st.pydeck_chart(
            pdk.Deck(
                map_style="light",
                map_provider="carto",
                initial_view_state=pdk.ViewState(
                    latitude=pts.lat.mean(), longitude=pts.lon.mean(), zoom=3
                ),
                layers=[
                    pdk.Layer(
                        "ScatterplotLayer",
                        data=pts,
                        get_position="[lon, lat]",
                        get_radius=6000,
                        get_fill_color=[37, 99, 235, 160],
                        pickable=True,
                    )
                ],
                tooltip={"text": "Observation {record_id}"},
            )
        )
        with st.expander("Weather at an observation point"):
            point = st.selectbox(
                "Observation on this table page",
                data["records"],
                format_func=lambda r: f"#{r['record_id']} · {r['timestamp']} · {float(r['vehicle_gps_latitude']):.3f}, {float(r['vehicle_gps_longitude']):.3f}",
            )
            mode = st.radio(
                "Weather period",
                ["Historical day", "Current conditions"],
                horizontal=True,
            )
            if st.button("Fetch Open-Meteo weather"):
                query = {
                    "latitude": point["vehicle_gps_latitude"],
                    "longitude": point["vehicle_gps_longitude"],
                    "mode": "current" if mode == "Current conditions" else "historical",
                }
                if query["mode"] == "historical":
                    query["day"] = point["timestamp"][:10]
                st.json(api("GET", "/api/weather", params=query))
                st.caption(
                    "Open-Meteo estimates use the returned timezone. The original observation timezone is unknown."
                )
    st.subheader("Observation records")
    frame = pd.DataFrame(data["records"])
    c1, c2, c3 = st.columns([2, 1, 1])
    c1.selectbox(
        "Sort all filtered rows by",
        list(frame.columns),
        key=module + "-sort",
        format_func=label,
    )
    c2.checkbox("Descending", key=module + "-desc")
    c3.number_input(
        "Page",
        min_value=1,
        max_value=ceil(k["observations"] / 100),
        step=1,
        key=page_key,
    )
    st.dataframe(frame, hide_index=True, width="stretch")
    if st.button("Prepare filtered CSV"):
        scope = {k: v for k, v in params.items() if k in ("start", "end", "risk")}
        st.session_state["export"] = (
            key,
            api("POST", "/api/exports/observations", json=scope, binary=True),
        )
    export = st.session_state.get("export")
    if export and export[0] == key:
        st.download_button(
            "Download filtered CSV",
            export[1],
            f"{module}-{period[0]}-{period[1]}.csv",
            "text/csv",
        )
    st.caption(
        "Scores retain source scales. Currency and unspecified units require source-owner confirmation."
    )
