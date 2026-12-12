import csv
import hashlib
import io
from collections import Counter
from datetime import datetime
from decimal import Decimal

from sqlalchemy import text

from backend.catalog import COLUMNS, CSV, CSV_SHA256, METRICS, RISKS
from backend.db import advisory_lock, engine


def profile(data):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    if reader.fieldnames != list(COLUMNS):
        raise ValueError("Unexpected CSV columns or order.")
    seen, labels, candidates = set(), Counter(), 0
    for r in reader:
        if set(r) != set(COLUMNS) or not all(r.values()):
            raise ValueError("Incomplete source row.")
        stamp = datetime.fromisoformat(r["timestamp"])
        if stamp.tzinfo or stamp in seen or r["risk_classification"] not in RISKS:
            raise ValueError("Unexpected timestamp or classification.")
        seen.add(stamp)
        if not all(Decimal(r[k]).is_finite() for k in METRICS):
            raise ValueError("Non-finite source value.")
        if not (
            -90 <= Decimal(r["vehicle_gps_latitude"]) <= 90
            and -180 <= Decimal(r["vehicle_gps_longitude"]) <= 180
            and 0 <= Decimal(r["delay_probability"]) <= 1
        ):
            raise ValueError("Invalid coordinates or probability.")
        labels[r["risk_classification"]] += 1
        candidates += r["risk_classification"] == "High Risk" and Decimal(
            r["delay_probability"]
        ) > Decimal("0.65")
    if (
        len(seen) != 32065
        or candidates != 15440
        or list(labels[k] for k in RISKS) != [23944, 5011, 3110]
    ):
        raise ValueError("Source does not match the version 1 baseline.")
    return {
        "rows": len(seen),
        "start": min(seen),
        "end": max(seen),
        "risk": dict(labels),
        "candidates": candidates,
    }


def ingest():
    data = CSV.read_bytes()
    baseline, digest = profile(data), hashlib.sha256(data).hexdigest()
    if digest != CSV_SHA256:
        raise ValueError(
            "Unexpected source checksum. Review the version 1 input before import."
        )
    with engine("MIGRATION_DATABASE_URL").begin() as conn:
        advisory_lock(conn, "supplychain-csv")
        previous = conn.scalar(text("SELECT checksum FROM legacy.import_manifest"))
        count = conn.scalar(text("SELECT count(*) FROM legacy.tbl_supply_chain_raw"))
        if previous == digest and count == baseline["rows"]:
            return "CSV already loaded."
        if previous or count:
            raise ValueError("Existing source data differs. Import cancelled.")
        # PostgreSQL counts time spent receiving COPY data from the client.
        # Allow slow session-pooler uploads for this setup transaction only.
        conn.exec_driver_sql("SET LOCAL statement_timeout = '15min'")
        fields = ", ".join(COLUMNS.values())
        with conn.connection.driver_connection.cursor() as cur:
            with cur.copy(
                f"COPY legacy.tbl_supply_chain_raw (record_id,{fields}) FROM STDIN"
            ) as copy:
                reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))
                next(reader)
                for idx, row in enumerate(reader, 1):
                    copy.write_row((idx, *row))
        result = conn.execute(
            text("""SELECT count(*), count(*) FILTER (WHERE risk_cls_txt='High Risk'
                                      AND delay_prob_dec>0.65) FROM legacy.tbl_supply_chain_raw""")
        ).one()
        if tuple(result) != (baseline["rows"], baseline["candidates"]):
            raise ValueError("Import verification failed.")
        conn.execute(
            text(
                "INSERT INTO legacy.import_manifest(checksum,row_count) VALUES (:d,:n)"
            ),
            {"d": digest, "n": baseline["rows"]},
        )
    return baseline


if __name__ == "__main__":
    from scripts.cli import run

    run(ingest)
