from backend.catalog import COLUMNS, METRICS, MODULES, VIEW
from backend.config import ServiceError
from backend.db import engine, one, rows
from backend.models import Filters

CANDIDATE = "risk_classification='High Risk' AND delay_probability>0.65"


def metrics_checked(metrics):
    if (
        not metrics
        or len(metrics) > 6
        or len(set(metrics)) != len(metrics)
        or any(m not in METRICS for m in metrics)
    ):
        raise ServiceError(
            "Choose one to six distinct metrics from the schema.",
            422,
            "invalid_metrics",
        )
    return metrics


def dashboard(
    module,
    filters: Filters,
    page=1,
    sort="record_id",
    descending=False,
    distribution=None,
):
    if module not in MODULES:
        raise ServiceError("Unknown dashboard module.", 404, "not_found")
    metrics = MODULES[module]
    if sort not in ("record_id", *COLUMNS) or (
        distribution and distribution not in metrics
    ):
        raise ServiceError("Unknown chart or sort field.", 422, "invalid_field")
    where, args = filters.where()
    source = f" FROM {VIEW}{where}"
    metric = distribution or metrics[0]
    averages = ", ".join(f"avg({m}) AS {m}" for m in metrics)
    with engine().connect() as conn:
        kpi = one(
            conn,
            f"""SELECT count(*) AS observations, min(timestamp) AS first, max(timestamp) AS last,
            count(*) FILTER (WHERE risk_classification='High Risk') AS high_risk,
            count(*) FILTER (WHERE {CANDIDATE}) AS escalation_candidates,
            count(*) FILTER (WHERE iot_temperature>4) AS above_four,
            count(*) FILTER (WHERE iot_temperature>4 AND eta_variation_hours>1) AS diversion_candidates,
            avg(delay_probability) AS mean_delay, avg(order_fulfillment_status) AS mean_fulfillment {source}""",
            args,
        )
        risks = rows(
            conn,
            "SELECT risk_classification, count(*) AS observations"
            + source
            + " GROUP BY 1 ORDER BY 1",
            args,
        )
        trends = rows(
            conn,
            f"SELECT timestamp::date AS day, count(*) AS observations, {averages}{source} GROUP BY 1 ORDER BY 1",
            args,
        )
        histogram = rows(
            conn,
            f"""WITH values_in_scope AS (SELECT {metric} AS v {source}),
            bounds AS (SELECT min(v) AS lo, max(v) AS hi FROM values_in_scope)
            SELECT min(v) AS low, max(v) AS high, count(*) AS observations FROM values_in_scope CROSS JOIN bounds
            GROUP BY CASE WHEN hi=lo THEN 1 ELSE least(20,width_bucket(v,lo,hi,20)) END ORDER BY min(v)""",
            args,
        )
        records = rows(
            conn,
            f"SELECT *{source} ORDER BY {sort} {'DESC' if descending else 'ASC'}, record_id LIMIT 100 OFFSET :offset",
            {**args, "offset": (page - 1) * 100},
        )
        points = []
        if module == "transportation":
            points = rows(
                conn,
                f"""SELECT vehicle_gps_latitude AS lat, vehicle_gps_longitude AS lon, record_id {source}
                ORDER BY md5(record_id::text) LIMIT 1200""",
                args,
            )
    return dict(
        kpis=kpi,
        risks=risks,
        trends=trends,
        distribution=histogram,
        metric=metric,
        metrics=metrics,
        records=records,
        points=points,
        page=page,
        page_size=100,
    )


def analyze(metrics, filters: Filters, group_by, kind):
    metrics_checked(metrics)
    where, args = filters.where()
    groups = {
        "risk_classification": "risk_classification",
        "month": "date_trunc('month',timestamp)",
    }
    group = groups.get(group_by)
    if kind == "comparison" and not group:
        raise ServiceError("A comparison requires a grouping.", 422, "invalid_group")
    if kind == "correlation":
        if len(metrics) != 2:
            raise ServiceError(
                "Correlation requires two metrics.", 422, "invalid_metrics"
            )
        fields = [f"corr({metrics[0]}, {metrics[1]}) AS correlation"]
    else:
        fields = [
            f"{op}({m}) AS {m}_{op}"
            for m in metrics
            for op in ("min", "avg", "max", "stddev_pop")
        ]
    fields.insert(0, "count(*) AS observations")
    if group:
        fields.insert(0, group + " AS category")
    sql = f"SELECT {', '.join(fields)} FROM {VIEW}{where}" + (
        " GROUP BY 1 ORDER BY 1" if group else ""
    )
    with engine().connect() as conn:
        return rows(conn, sql, args)
