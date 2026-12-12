from backend.analytics import CANDIDATE
from backend.catalog import VIEW
from backend.db import engine, one, rows

# Scope prerequisites are absent from the source. No user or LLM assertion promotes
# a record to verified applicability. Bind the rules to the reviewed source artifact.
SOP_HASH = "a920645b4af242a8de35430a3bf93e1d64eacd6346d2a46916ae874799afd9b0"
RULES = (
    (
        "temperature",
        "iot_temperature>4",
        "1. Temperature Control & Spoilage Prevention (Cold-Chain)",
        "Requires verified fresh perishable cargo and Celsius.",
        "Contact the driver to restart auxiliary cooling.",
    ),
    (
        "diversion",
        "iot_temperature>4 AND eta_variation_hours>1",
        "1. Temperature Control & Spoilage Prevention (Cold-Chain)",
        "Also requires verified ETA delay semantics.",
        "Recommend the nearest emergency cold-storage facility.",
    ),
    (
        "port",
        "port_congestion_level>7",
        "2. Route Congestion & Diversion Tactics",
        "Requires verified LA or Long Beach port.",
        "Recommend the Inland Empire Overflow Depot (San Bernardino).",
    ),
    (
        "escalation",
        CANDIDATE,
        "3. Risk Classification Triggers",
        "Requires verified applicability of the supplied SOP.",
        "Recommend the Tier 2 Logistics Manager.",
    ),
)


def assess(filters):
    where, params = filters.where()
    with engine().connect() as conn:
        policy = rows(
            conn,
            "SELECT name,version FROM assistant.documents WHERE active AND content_hash=:d",
            {"d": SOP_HASH},
        )
        fields = ", ".join(
            f"count(*) FILTER (WHERE {condition}) AS {key}"
            for key, condition, *_ in RULES
        )
        counts = one(
            conn, f"SELECT count(*) AS observations,{fields} FROM {VIEW}{where}", params
        )
        labels = rows(
            conn,
            f"SELECT risk_classification,count(*) AS observations FROM {VIEW}{where} GROUP BY 1",
            params,
        )
    rules = (
        [
            dict(
                rule=key,
                condition=condition,
                numerical_matches=counts[key],
                section=section,
                prerequisite=why,
                status="candidate" if counts[key] else "insufficient_context",
                recommendation_if_verified=action,
            )
            for key, condition, section, why, action in RULES
        ]
        if policy
        else []
    )
    return {
        "observations": counts["observations"],
        "recorded_labels": labels,
        "rules": rules,
    }, policy
