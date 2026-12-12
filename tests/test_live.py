import pytest
from langchain_groq import ChatGroq

from backend import rag
from backend.config import groq_model, setting
from backend.weather import conditions
from scripts.verify_setup import verify

pytestmark = pytest.mark.live


def test_configured_database():
    assert verify()


def test_indexed_policy():
    assert rag.retrieve("Which delay probability requires Tier 2 escalation?")


def test_weather_service():
    from datetime import date

    data, source = conditions(
        33.50781833905297, -117.03690240506452, "historical", date(2021, 1, 1)
    )
    assert data["values"] and source["timezone"]


def test_groq_tools():
    from backend.tools import registry

    tools = registry(None, None, None, {}, False)
    model = ChatGroq(
        api_key=setting("GROQ_API_KEY"),
        model=groq_model(),
        timeout=18,
        temperature=0,
        max_retries=0,
    )
    answer = model.bind_tools(list(tools.values())).invoke(
        "Use a tool to retrieve the SOP's fresh-perishable temperature policy."
    )
    assert any(c["name"] == "search_compliance_sop" for c in answer.tool_calls)
