import argparse

from sqlalchemy import text

from backend.catalog import CSV, SOP, VIEW
from backend.db import ROLES, engine, rows
from backend.rag import MODEL_ID
from backend.risk import SOP_HASH
from scripts.ingest_legacy_data import profile


def verify(*, permissions_only=False):
    baseline = None if permissions_only else profile(CSV.read_bytes())
    for key, role in ROLES.items():
        with engine(key).connect() as conn:
            rights = rows(
                conn,
                """SELECT n.nspname AS schema,c.relname AS name, p.privilege
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','TRIGGER','REFERENCES']) p(privilege)
                WHERE c.relkind IN ('r','v','m','p','f') AND n.nspname IN ('legacy','semantic','assistant','public')
                  AND has_schema_privilege(n.oid,'USAGE') AND has_table_privilege(c.oid,p.privilege)""",
            )
            expected = set()
            if role in ("sc_app", "sc_reader"):
                expected.add((VIEW, "SELECT"))
            if role == "sc_audit":
                expected.add(("assistant.agent_audit_logs", "INSERT"))
            if role == "sc_app":
                for name in (
                    "agent_audit_logs",
                    "profiles",
                    "documents",
                    "document_chunks",
                    "reports",
                    "chat_messages",
                    "chat_sessions",
                ):
                    expected.add(("assistant." + name, "SELECT"))
                    if name not in ("agent_audit_logs", "profiles"):
                        expected.add(("assistant." + name, "INSERT"))
                expected.add(("assistant.documents", "DELETE"))
            actual = {(f"{r['schema']}.{r['name']}", r["privilege"]) for r in rights}
            if actual != expected:
                raise ValueError(
                    f"Unexpected effective table grants for {role}. Review permissions."
                )
            column_grants = rows(
                conn,
                """SELECT c.relname AS name,a.attname AS col,acl.privilege_type AS privilege
                FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
                CROSS JOIN LATERAL aclexplode(a.attacl) acl
                WHERE n.nspname IN ('legacy','semantic','assistant','public') AND has_schema_privilege(n.oid,'USAGE')
                AND (acl.grantee=0 OR acl.grantee=(SELECT oid FROM pg_roles WHERE rolname=current_user))""",
            )
            allowed_columns = (
                {
                    ("documents", "active", "UPDATE"),
                    ("chat_sessions", "updated_at", "UPDATE"),
                }
                if role == "sc_app"
                else set()
            )
            if {
                (r["name"], r["col"], r["privilege"]) for r in column_grants
            } != allowed_columns:
                raise ValueError(f"Unexpected column grants for {role}.")
            if role == "sc_reader":
                read_only, timeout_ms = conn.exec_driver_sql(
                    """SELECT current_setting('transaction_read_only') = 'on',
                       setting::int FROM pg_settings WHERE name='statement_timeout'"""
                ).one()
                if not read_only or not 0 < timeout_ms <= 10000:
                    raise ValueError(
                        "Unexpected SQL reader transaction or timeout settings."
                    )
                conn.exec_driver_sql(f"SELECT * FROM {VIEW} LIMIT 0")
            if permissions_only:
                continue
            if role == "sc_reader":
                result = conn.execute(
                    text(f"""SELECT count(*),min(timestamp),max(timestamp),
                    count(*) FILTER (WHERE risk_classification='High Risk' AND delay_probability>0.65)
                    FROM {VIEW}""")
                ).one()
                if result != (
                    baseline["rows"],
                    baseline["start"],
                    baseline["end"],
                    baseline["candidates"],
                ):
                    raise ValueError("Database baseline differs from the CSV.")
            if role == "sc_app" and not conn.scalar(
                text("""SELECT count(*) FROM assistant.documents d
                    JOIN assistant.document_chunks c ON d.id=c.document_id WHERE active AND d.name=:name
                    AND d.content_hash=:hash AND d.model=:model AND d.version='2.4'"""),
                {"name": SOP.name, "hash": SOP_HASH, "model": MODEL_ID},
            ):
                raise ValueError("The supplied v2.4 SOP index is missing or inactive.")
    if permissions_only:
        return "Verified three runtime identities, table and column grants, semantic access and SQL reader limits."
    return "Verified three runtime identities, table grants, observation baseline and indexed document presence."


if __name__ == "__main__":
    from scripts.cli import run

    parser = argparse.ArgumentParser(
        description="Verify the configured database roles and imported data."
    )
    parser.add_argument(
        "--permissions-only",
        action="store_true",
        help="Check role access before data ingestion.",
    )
    options = parser.parse_args()
    run(lambda: verify(permissions_only=options.permissions_only))
