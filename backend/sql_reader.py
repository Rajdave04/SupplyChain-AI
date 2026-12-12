import re

import sqlglot
from sqlglot import exp

from backend.catalog import COLUMNS, VIEW
from backend.config import ServiceError, limit
from backend.db import engine

# Positive grammar for a single semantic relation. No subqueries, joins, casts,
# function namespaces, custom operators, wildcards over other relations or commands.
NODES = set(
    """Select From Table Identifier Column Star Literal Null Boolean Alias Where Group Having Order Ordered Limit
    Offset Distinct Count Sum Avg Min Max Round StddevPop VariancePop Corr Abs And Or Not Paren EQ NEQ LT LTE GT GTE
    Between In Is Add Sub Mul Div Neg Filter TimestampTrunc DateTrunc Var""".split()
)


def denied():
    return ServiceError(
        "SQL is outside the approved read-only query grammar.", 403, "sql_denied"
    )


def validate(sql):
    if len(sql) > 4000 or "\x00" in sql:
        raise denied()
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError:
        raise ServiceError("Invalid PostgreSQL syntax.", 422, "sql_syntax") from None
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise denied()
    tree = statements[0]
    nodes = list(tree.walk())
    if len(nodes) > 220 or any(type(n).__name__ not in NODES for n in nodes):
        raise denied()
    tables = list(tree.find_all(exp.Table))
    if (
        len(tables) != 1
        or tables[0].catalog
        or f"{tables[0].db}.{tables[0].name}" != VIEW
    ):
        raise denied()
    aliases = {n.alias for n in tree.find_all(exp.Alias)}
    # Require each result expression to depend on observation data.
    for projection in tree.expressions:
        if not projection.find(exp.Column, exp.Star):
            raise denied()
    for n in nodes:
        if isinstance(n, exp.Identifier) and not re.fullmatch(
            r"[a-z_][a-z0-9_]{0,62}", n.name
        ):
            raise denied()
        if isinstance(n, exp.Column):
            if n.catalog or n.db or (n.table and n.table != tables[0].name):
                raise denied()
            if n.name not in {*COLUMNS, "record_id", "*"} and not (
                n.name in aliases and isinstance(n.parent, exp.Ordered)
            ):
                raise ServiceError(
                    "Column is outside the schema dictionary.", 422, "sql_schema"
                )
        if isinstance(n, exp.Var) and n.name.upper() not in (
            "DAY",
            "MONTH",
            "YEAR",
            "WEEK",
            "HOUR",
            "QUARTER",
        ):
            raise denied()
        if isinstance(n, exp.Star) and any(n.args.values()):
            raise denied()
    return tree.sql(
        dialect="postgres", comments=False, unsupported_level=sqlglot.ErrorLevel.RAISE
    )


def query(sql):
    approved = validate(sql)
    maximum = limit("MAX_SQL_ROWS", 100)
    with engine("AGENT_READONLY_DATABASE_URL").begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        conn.exec_driver_sql("SET LOCAL search_path TO pg_catalog,semantic")
        conn.exec_driver_sql(
            f"SET LOCAL statement_timeout = {limit('SQL_TIMEOUT_SECONDS', 10) * 1000}"
        )
        try:
            # SQL was re-serialized from the accepted AST. No SQLAlchemy bind interpretation.
            cur = conn.connection.driver_connection.execute(
                f"SELECT * FROM ({approved}) AS result LIMIT {maximum + 1}"
            )
            columns = [c.name for c in cur.description]
            values = cur.fetchall()
        except Exception as exc:
            code = getattr(exc, "sqlstate", None)
            if code in ("42601", "42703", "42803", "42883", "42702", "42P10", "42804"):
                raise ServiceError(
                    "Check column types, aggregation and grouping.", 422, "sql_schema"
                ) from None
            raise ServiceError(
                "Read-only query failed or exceeded its time limit.", 422, "sql_failed"
            ) from None
    return {
        "columns": columns,
        "rows": values[:maximum],
        "truncated": len(values) > maximum,
    }, approved
