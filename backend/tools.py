from datetime import date
from typing import Annotated, Literal

from langchain_core.tools import tool
from pydantic import Field

from backend import analytics, rag, risk, sql_reader, weather
from backend.catalog import VIEW
from backend.config import ServiceError
from backend.models import Filters, ToolResult
from backend.store import save_report


def result(data, evidence, warnings=(), empty=False):
    return ToolResult(
        status="empty" if empty else "ok",
        data=data,
        evidence=evidence,
        warnings=list(warnings),
    ).model_dump()


def registry(conn, uid, sid, evidence, allow_report):
    @tool
    def query_logistics_db(
        sql_query: Annotated[str, Field(min_length=1, max_length=4000)],
    ) -> dict:
        """Execute one PostgreSQL SELECT on semantic.vw_supply_chain. Use COUNT for totals."""
        data, approved = sql_reader.query(sql_query)
        return result(data, {"source": VIEW, "sql": approved}, empty=not data["rows"])

    @tool
    def search_compliance_sop(
        query: Annotated[str, Field(min_length=1, max_length=500)],
    ) -> dict:
        """Retrieve relevant sections of active policies. Cite exact version, section and scope."""
        matches = rag.retrieve(query)
        return result(
            {"sections": matches},
            {
                "sources": [
                    {
                        k: r[k]
                        for k in (
                            "name",
                            "version",
                            "section",
                            "page_number",
                            "chunk_id",
                            "content_hash",
                        )
                    }
                    for r in matches
                ]
            },
            [] if matches else ["No relevant SOP found."],
            empty=not matches,
        )

    @tool
    def fetch_weather_conditions(
        latitude: Annotated[float, Field(ge=-90, le=90)],
        longitude: Annotated[float, Field(ge=-180, le=180)],
        mode: Literal["historical", "current"],
        day: date | None = None,
    ) -> dict:
        """Get Open-Meteo estimates for explicit coordinates and requested date or current conditions."""
        data, source = weather.conditions(latitude, longitude, mode, day)
        return result(
            data,
            source,
            [
                "Weather estimates use the returned timezone. Dataset clock alignment is unverified."
            ],
        )

    @tool
    def analyze_logistics_data(
        metrics: Annotated[list[str], Field(min_length=1, max_length=6)],
        filters: Filters,
        kind: Literal["descriptive", "comparison", "correlation"] = "descriptive",
        group_by: Literal["risk_classification", "month"] | None = None,
    ) -> dict:
        """Compute full-population descriptive statistics, grouped comparisons or paired correlation."""
        values = analytics.analyze(metrics, filters, group_by, kind)
        return result(
            {"groups": values},
            {
                "source": VIEW,
                "filters": filters.model_dump(mode="json"),
                "metrics": metrics,
                "group_by": group_by,
                "analysis": kind,
            },
            ["Association does not establish causation."]
            if kind == "correlation"
            else [],
            empty=not any(r["observations"] for r in values),
        )

    @tool
    def assess_supply_chain_risk(filters: Filters) -> dict:
        """Count deterministic SOP numerical candidates and existing risk labels; verify scope before acting."""
        data, policy = risk.assess(filters)
        warnings = [
            "Source lacks verified cargo type, port identity and policy applicability."
        ]
        if not policy:
            warnings.append(
                "Reviewed SOP is not active. Rule recommendations are unavailable."
            )
        return result(
            data,
            {
                "source": VIEW,
                "filters": filters.model_dump(mode="json"),
                "policy": policy,
            },
            warnings,
            empty=not data["observations"],
        )

    @tool
    def generate_report(
        title: Annotated[str, Field(min_length=1, max_length=120)],
        evidence_refs: Annotated[list[str], Field(min_length=1, max_length=10)],
        scope: Annotated[str, Field(min_length=1, max_length=300)],
    ) -> dict:
        """Save a Markdown report from verified conversation evidence after explicit user authorization."""
        if not allow_report:
            raise ServiceError(
                "Report generation requires permission for this turn.",
                403,
                "report_denied",
            )
        data = save_report(conn, uid, sid, title, scope, evidence_refs, evidence)
        return result(data, {"source": "Saved report", "evidence_refs": evidence_refs})

    return {
        t.name: t
        for t in (
            query_logistics_db,
            search_compliance_sop,
            fetch_weather_conditions,
            analyze_logistics_data,
            assess_supply_chain_risk,
            generate_report,
        )
    }
