"""Install the reviewed initial migration atomically. Never adopt colliding objects."""

import hashlib

from psycopg import sql
from sqlalchemy import text

from backend.catalog import ROOT
from backend.db import advisory_lock, engine


def install(conn):
    ddl = (ROOT / "sql/001_supply_chain.sql").read_text(encoding="utf8")
    version = hashlib.sha256(ddl.encode()).hexdigest()
    advisory_lock(conn, "supplychain-setup-v1")
    if conn.scalar(text("SELECT to_regclass('assistant.schema_version') IS NOT NULL")):
        if conn.scalar(text("SELECT version FROM assistant.schema_version")) == version:
            return "Migration already installed."
        raise ValueError("Unexpected migration version. Review the target database.")

    # The initial migration removes PUBLIC TEMP. Preserve effective access for
    # pre-existing logins that otherwise depend on this grant, before creating ours.
    driver = conn.connection.driver_connection
    database = conn.scalar(text("SELECT current_database()"))
    dependent = (
        conn.execute(
            text("""
        SELECT rolname FROM pg_roles r
        WHERE rolcanlogin AND NOT rolsuper AND has_database_privilege(r.oid,current_database(),'TEMP')
          AND NOT EXISTS (
            SELECT FROM pg_database d
            CROSS JOIN LATERAL aclexplode(coalesce(d.datacl,acldefault('d',d.datdba))) a
            WHERE datname=current_database() AND a.privilege_type='TEMPORARY'
              AND a.grantee<>0 AND pg_has_role(r.oid,a.grantee,'USAGE')
          )
    """)
        )
        .scalars()
        .all()
    )
    for role in dependent:
        driver.execute(
            sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}").format(
                sql.Identifier(database), sql.Identifier(role)
            )
        )
    driver.execute(ddl, prepare=False)
    conn.execute(
        text("INSERT INTO assistant.schema_version VALUES (:v)"), {"v": version}
    )
    return "Migration installed."


def setup():
    with engine("MIGRATION_DATABASE_URL").begin() as conn:
        return install(conn)


if __name__ == "__main__":
    from scripts.cli import run

    run(setup)
