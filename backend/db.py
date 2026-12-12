from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url

from backend.config import ServiceError, setting

ROLES = {
    "DATABASE_URL": "sc_app",
    "AGENT_READONLY_DATABASE_URL": "sc_reader",
    "AUDIT_DATABASE_URL": "sc_audit",
}


@lru_cache
def engine(key="DATABASE_URL"):
    url = make_url(setting(key))
    if url.drivername != "postgresql+psycopg" or url.query.get("sslmode") not in (
        "require",
        "verify-ca",
        "verify-full",
    ):
        raise ServiceError("A native psycopg TLS connection is required.")
    expected = ROLES.get(key)
    if expected and (url.username or "").split(".")[0] != expected:
        raise ServiceError("Runtime database identity is misconfigured.")
    pool = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_timeout=5,
        hide_parameters=True,
        connect_args={"connect_timeout": 6, "prepare_threshold": None},
    )

    if expected:

        @event.listens_for(pool, "connect")
        def verify(conn, _record):
            with conn.cursor() as cur:
                cur.execute("""SELECT current_user, rolsuper OR rolcreaterole OR rolcreatedb OR rolbypassrls OR rolreplication
                               OR EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
                               OR has_database_privilege(current_database(),'CREATE')
                               OR has_database_privilege(current_database(),'TEMP')
                               OR has_schema_privilege('public','CREATE')
                               FROM pg_roles r WHERE rolname=current_user""")
                identity, privileged = cur.fetchone()
                if identity != expected or privileged:
                    raise ServiceError("Unsafe effective database role.")
                cur.execute(
                    """SELECT EXISTS (
                    SELECT FROM pg_namespace WHERE nspname IN ('legacy','semantic','assistant','extensions','public')
                    AND has_schema_privilege(oid,'CREATE')) OR has_schema_privilege('legacy','USAGE')
                    OR has_schema_privilege('assistant','USAGE') <> %s
                    OR has_schema_privilege('semantic','USAGE') <> %s""",
                    (expected != "sc_reader", expected != "sc_audit"),
                )
                if cur.fetchone()[0]:
                    raise ServiceError("Unsafe effective schema privileges.")
                if expected in ("sc_reader", "sc_audit"):
                    cur.execute("""SELECT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                        WHERE n.nspname IN ('legacy','semantic','assistant','public') AND c.relkind IN ('r','v','p','m','f')
                        AND has_schema_privilege(n.oid,'USAGE') AND (
                            (has_any_column_privilege(c.oid,'SELECT') AND NOT
                                (current_user='sc_reader' AND n.nspname='semantic' AND c.relname='vw_supply_chain'))
                            OR (has_any_column_privilege(c.oid,'INSERT') AND NOT
                                (current_user='sc_audit' AND n.nspname='assistant' AND c.relname='agent_audit_logs'))
                            OR has_any_column_privilege(c.oid,'UPDATE,REFERENCES')
                            OR has_table_privilege(c.oid,'DELETE,TRUNCATE,TRIGGER')))""")
                    if cur.fetchone()[0]:
                        raise ServiceError("Unsafe effective runtime grants.")
            conn.rollback()

    return pool


def rows(conn, sql, params=None):
    return [dict(r) for r in conn.execute(text(sql), params or {}).mappings()]


def one(conn, sql, params=None):
    values = rows(conn, sql, params)
    if not values:
        raise ServiceError("Requested resource was not found.", 404, "not_found")
    return values[0]


def advisory_lock(conn, key):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": key}
    )
