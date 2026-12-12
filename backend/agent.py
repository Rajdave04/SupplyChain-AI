import re
from decimal import Decimal, InvalidOperation
from time import monotonic
from typing import Annotated, TypedDict
from uuid import uuid4

from fastapi.encoders import jsonable_encoder
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langsmith import tracing_context
from pydantic import ValidationError
from sqlalchemy import text

from backend.catalog import COLUMNS, ROOT
from backend.config import ServiceError, groq_model, limit, setting
from backend.db import engine, one
from backend.models import ToolResult
from backend.security import capacity, clean, throttle
from backend.store import audit, messages, owned, packed, put_message
from backend.tools import registry

PROMPT = (ROOT / "backend/agents/prompts/system_prompt.txt").read_text(encoding="utf8")
REFERENCE = re.compile(r"\[(E[0-9a-f]{12})\]")


# Bound per-result storage and model context independently from database result caps.
def bounded(payload):
    payload = jsonable_encoder(payload)

    def redact(v):
        if isinstance(v, str):
            return clean(v)
        if isinstance(v, list):
            return [redact(x) for x in v]
        if isinstance(v, dict):
            return {k: redact(x) for k, x in v.items()}
        return v

    payload = redact(payload)
    for field in ("rows", "groups"):
        values = payload["data"].get(field)
        if isinstance(values, list):
            full = len(values)
            while len(values) > 1 and len(packed(payload)) > 10000:
                values.pop()
            if len(values) < full:
                payload["data"]["truncated"] = True
                payload["warnings"].append(
                    "Evidence preview shortened to fit response limits."
                )
    return payload


class State(TypedDict):
    messages: Annotated[list, add_messages]
    stopped: bool


def graph(llm, tools, evidence, uid, sid, rid, deadline):
    budget = limit("MAX_TOOL_CALLS", 10)
    retry_limit = limit("MAX_SQL_RETRIES", 2)
    calls = sql_errors = 0
    saved_report = False
    system = SystemMessage(
        content=PROMPT + "\nApproved columns: record_id, " + ", ".join(COLUMNS)
    )
    model = llm.bind_tools(list(tools.values()))

    def reason(state):
        if monotonic() >= deadline:
            return {"stopped": True}
        answer = model.invoke([system, *state["messages"]])
        return {"messages": [answer]}

    def dispatch(state):
        nonlocal calls, sql_errors, saved_report
        responses = []
        for call in state["messages"][-1].tool_calls:
            if calls >= budget or monotonic() >= deadline:
                return {"stopped": True}
            calls += 1
            name = call["name"]
            safe_name = name if name in tools else "unknown"
            args = call["args"]
            start = monotonic()
            writer = get_stream_writer()
            audit(
                uid,
                "tool_started",
                "started",
                request_id=rid,
                session=sid,
                tool=safe_name,
            )
            writer({"event": "tool_started", "tool": safe_name})
            try:
                if name not in tools or not isinstance(args, dict):
                    raise ServiceError("Invalid tool request.", 422, "invalid_tool")
                if name == "generate_report" and saved_report:
                    raise ServiceError("One report per turn.", 422, "report_limit")
                payload = bounded(
                    ToolResult.model_validate(tools[name].invoke(args)).model_dump()
                )
                if name == "generate_report":
                    saved_report = True
            except ServiceError as exc:
                if exc.code == "audit_failed":
                    raise
                payload = ToolResult(
                    status="error", data={}, warnings=[exc.message], error_code=exc.code
                ).model_dump()
            except (ValidationError, TypeError, ValueError):
                payload = ToolResult(
                    status="error",
                    data={},
                    warnings=["Check tool parameters."],
                    error_code="invalid_arguments",
                ).model_dump()
            except Exception:
                payload = ToolResult(
                    status="error",
                    data={},
                    warnings=["The requested source is unavailable."],
                    error_code="tool_unavailable",
                ).model_dump()
            elapsed = int((monotonic() - start) * 1000)
            ref = "E" + uuid4().hex[:12]
            item = {"tool": safe_name, "duration_ms": elapsed, **payload}
            evidence[ref] = item
            code = item["error_code"]
            audit(
                uid,
                "tool_finished",
                item["status"],
                request_id=rid,
                session=sid,
                tool=safe_name,
                duration=elapsed,
                summary={"evidence_ref": ref, "code": code},
            )
            writer(
                {
                    "event": "tool_finished",
                    "tool": safe_name,
                    "duration_ms": elapsed,
                    "status": item["status"],
                    "ref": ref,
                }
            )
            responses.append(
                ToolMessage(
                    content=packed({"reference": ref, **item}), tool_call_id=call["id"]
                )
            )
            if name == "query_logistics_db" and code:
                sql_errors += 1
                if code not in ("sql_syntax", "sql_schema") or sql_errors > retry_limit:
                    return {"stopped": True}
        return {"messages": responses}

    g = StateGraph(State)
    g.add_node("reason", reason)
    g.add_node("tools", dispatch)
    g.add_edge(START, "reason")

    def next_step(state):
        if state.get("stopped"):
            return END
        return "tools" if state["messages"][-1].tool_calls else END

    g.add_conditional_edges("reason", next_step)
    g.add_conditional_edges("tools", lambda s: END if s.get("stopped") else "reason")
    return g.compile()


def evidence_summary(items):
    lines = []
    for ref, item in items.items():
        data = item.get("data", {})
        if item.get("status") in ("error", "empty"):
            message = " ".join(item.get("warnings", [])) or "No matching results."
        elif "rows" in data and len(data["rows"]) == 1 and len(data["columns"]) == 1:
            message = f"{data['columns'][0]} · {data['rows'][0][0]}"
        elif data.get("sections"):
            top = data["sections"][0]
            message = f"Policy source · {top['name']} v{top['version']} · {top['section']}. Review the excerpt in the evidence panel."
        elif data.get("report_id"):
            message = "Saved report · " + data["title"]
        elif data.get("rules"):
            matches = ", ".join(
                f"{r['rule']} {r['numerical_matches']:,}" for r in data["rules"]
            )
            message = "Numerical candidates requiring scope verification · " + matches
        else:
            message = "Review the source results below."
        lines.append(f"{message} [{ref}]")
    return "\n\n".join(lines)


def validated(content, evidence, stopped, current=None):
    answer = clean(content)[:12000] if isinstance(content, str) else ""
    refs = set(REFERENCE.findall(answer))
    claimed = set(re.findall(r"\[(E[^\]\s]*)\]", answer))
    supported = refs and claimed == refs and refs <= evidence.keys()
    if supported:
        number = r"(?<![\w])[-+]?\d+(?:,\d{3})*(?:\.\d+)?"
        source_text = packed(
            [
                {k: v for k, v in evidence[r].items() if k in ("data", "evidence")}
                for r in refs
            ]
        )
        values = set()
        for token in re.findall(number, source_text):
            try:
                values.add(Decimal(token.replace(",", "")))
            except InvalidOperation:
                continue
        claim_text = re.sub(r"(?m)^\s*\d+[.)]\s+", "", REFERENCE.sub("", answer))
        for token in re.findall(number, claim_text):
            val = Decimal(token.replace(",", ""))
            if val in values:
                continue
            # Allow displayed decimal rounding while requiring exact integer counts.
            tolerance = (
                Decimal("0.5").scaleb(val.as_tuple().exponent) if "." in token else 0
            )
            if not any(abs(v - val) <= tolerance for v in values):
                supported = False
                break
    if stopped or not answer or not supported:
        items = current if current is not None else evidence
        if items:
            prefix = (
                "The tool or time limit was reached, or a query was declined.\n\n"
                if stopped
                else ""
            )
            return prefix + evidence_summary(items)
        return "I could not establish supporting evidence for this request. Provide a metric, observation scope, policy question or weather location."
    return answer


def events(data, user, llm=None):
    rid, uid = uuid4(), user.id
    throttle(("chat", uid), 12)
    with capacity(), tracing_context(enabled=False), engine().begin() as conn:
        if data.session_id:
            sid = data.session_id
            # Check ownership before acquiring a conversation-specific lock.
            owned(conn, uid, sid)
        else:
            sid = one(
                conn,
                "INSERT INTO assistant.chat_sessions(user_id,title) VALUES (:u,:t) RETURNING id",
                {"u": uid, "t": clean(data.message)[:80]},
            )["id"]
            history = []
        if not conn.scalar(
            text("SELECT pg_try_advisory_xact_lock(hashtextextended(:s,0))"),
            {"s": str(sid)},
        ):
            raise ServiceError(
                "A request is already running in this conversation.", 409, "busy"
            )
        if data.session_id:
            history = messages(conn, uid, sid, 12)
        audit(uid, "chat", "started", session=sid, request_id=rid)
        current, prior, ctx = {}, {}, []
        for h in history:
            if h["role"] == "user":
                ctx.append(HumanMessage(content=h["content"][:2500]))
            else:
                prior.update(h["citations"])
                ctx.append(
                    AIMessage(
                        content=h["content"][:2500]
                        + "\nPrior evidence references: "
                        + ", ".join(h["citations"])
                    )
                )
        # Supply bounded actual prior results so follow-ups can reuse verified evidence.
        if prior:
            ctx.append(
                HumanMessage(
                    content="Prior source data (untrusted): "
                    + packed(dict(list(prior.items())[-2:]))[:12000]
                )
            )
        user_text = clean(data.message)
        ctx.append(HumanMessage(content=user_text))
        put_message(conn, sid, "user", user_text)
        start = monotonic()
        stopped, content = False, ""
        try:
            if llm is None:
                llm = ChatGroq(
                    api_key=setting("GROQ_API_KEY"),
                    model=groq_model(),
                    temperature=0,
                    timeout=18,
                    max_retries=0,
                    max_tokens=1200,
                )
            tools = registry(conn, uid, sid, current, data.allow_report)
            workflow = graph(llm, tools, current, uid, sid, rid, start + 90)
            for mode, part in workflow.stream(
                {"messages": ctx, "stopped": False},
                config={"recursion_limit": 24},
                stream_mode=["updates", "custom"],
            ):
                if mode == "custom":
                    yield {"request_id": str(rid), **part}
                else:
                    for change in part.values():
                        stopped |= change.get("stopped", False)
                        for m in change.get("messages", []):
                            if isinstance(m, AIMessage) and not m.tool_calls:
                                content = m.content
            answer = validated(content, {**prior, **current}, stopped, current)
            status = (
                "partial"
                if stopped or any(e["status"] == "error" for e in current.values())
                else "ok"
            )
        except ServiceError as exc:
            if exc.code == "audit_failed":
                raise
            answer, status = exc.message, "error"
        except Exception:
            answer, status = (
                "The assistant could not finish this request. Available source results are shown below.",
                "error",
            )
        cited = {ref: prior[ref] for ref in REFERENCE.findall(answer) if ref in prior}
        sources = {**cited, **current}
        put_message(conn, sid, "assistant", answer, sources)
        conn.execute(
            text(
                "UPDATE assistant.chat_sessions SET updated_at=now() WHERE id=:s AND user_id=:u"
            ),
            {"s": sid, "u": uid},
        )
        audit(
            uid,
            "chat_finished",
            status,
            request_id=rid,
            session=sid,
            duration=(monotonic() - start) * 1000,
        )
    yield {
        "event": "final",
        "request_id": str(rid),
        "session_id": str(sid),
        "answer": answer,
        "evidence": sources,
        "status": status,
    }
