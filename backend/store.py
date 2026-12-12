import html
import json
from uuid import uuid4

from fastapi.encoders import jsonable_encoder
from sqlalchemy import text

from backend.config import ServiceError
from backend.db import engine, one, rows
from backend.security import clean


def packed(obj):
    return json.dumps(jsonable_encoder(obj), ensure_ascii=False, allow_nan=False)


def audit(
    uid,
    event,
    status,
    *,
    request_id=None,
    session=None,
    tool=None,
    duration=0,
    summary=None,
):
    # Call sites supply only fixed event names, field names, codes, counts and IDs.
    try:
        with engine("AUDIT_DATABASE_URL").begin() as conn:
            conn.execute(
                text("""INSERT INTO assistant.agent_audit_logs
                (request_id,session_id,user_id,event,tool_name,summary,duration_ms,status)
                VALUES (:r,:s,:u,:e,:t,CAST(:p AS jsonb),:d,:status)"""),
                dict(
                    r=request_id or uuid4(),
                    s=session,
                    u=uid,
                    e=event,
                    t=tool,
                    p=packed(summary or {}),
                    d=max(0, int(duration)),
                    status=status,
                ),
            )
    except Exception:
        raise ServiceError(
            "Audit logging unavailable. Request stopped.", 503, "audit_failed"
        ) from None


def sessions(uid, offset):
    with engine().connect() as conn:
        return rows(
            conn,
            """SELECT id,title,updated_at FROM assistant.chat_sessions WHERE user_id=:u
            ORDER BY updated_at DESC,id LIMIT 50 OFFSET :o""",
            {"u": uid, "o": offset},
        )


def owned(conn, uid, sid):
    return one(
        conn,
        "SELECT id,title FROM assistant.chat_sessions WHERE id=:s AND user_id=:u",
        {"s": sid, "u": uid},
    )


def messages(conn, uid, sid, count=40, before=None):
    owned(conn, uid, sid)
    return rows(
        conn,
        """SELECT m.id,m.role,m.content,m.citations FROM assistant.chat_messages m
        JOIN assistant.chat_sessions s ON s.id=m.session_id WHERE s.user_id=:u AND s.id=:s
        AND (CAST(:before AS bigint) IS NULL OR m.id<:before) ORDER BY m.id DESC LIMIT :n""",
        dict(u=uid, s=sid, n=count, before=before),
    )[::-1]


def put_message(conn, sid, role, content, citations=None):
    conn.execute(
        text("""INSERT INTO assistant.chat_messages(session_id,role,content,citations)
        VALUES(:s,:r,:c,CAST(:e AS jsonb))"""),
        dict(s=sid, r=role, c=content, e=packed(citations or {})),
    )


def evidence_for(conn, uid, sid, refs, current):
    owned(conn, uid, sid)
    evidence = {}
    for ref in dict.fromkeys(refs):
        if (
            len(ref) != 13
            or not ref.startswith("E")
            or any(c not in "0123456789abcdef" for c in ref[1:])
        ):
            raise ServiceError("Unknown evidence reference.", 422, "invalid_evidence")
        item = current.get(ref)
        if item is None:
            matches = rows(
                conn,
                """SELECT m.citations -> :ref AS item FROM assistant.chat_messages m
                JOIN assistant.chat_sessions s ON s.id=m.session_id WHERE s.user_id=:u AND s.id=:s
                AND jsonb_exists(m.citations,:ref) LIMIT 1""",
                dict(ref=ref, u=uid, s=sid),
            )
            if not matches:
                raise ServiceError(
                    "Evidence unavailable in this conversation.",
                    422,
                    "invalid_evidence",
                )
            item = matches[0]["item"]
        evidence[ref] = item
    return evidence


def cell(value):
    if isinstance(value, (list, dict)):
        value = packed(value)
    return (
        html.escape(str(value))
        .replace("\n", " ")
        .replace("|", r"\|")
        .replace("`", "'")
        .strip()
    )


def report_table(columns, values):
    return "\n".join(
        "| " + " | ".join(map(cell, row)) + " |"
        for row in (columns, ["---"] * len(columns), *values)
    )


def report_data(data):
    if "columns" in data and "rows" in data:
        return [report_table(data["columns"], data["rows"])]
    blocks = []
    for key, value in data.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            columns = list(value[0])
            blocks.extend(
                [
                    key.replace("_", " ").capitalize(),
                    report_table(
                        columns, [[row.get(c, "") for c in columns] for row in value]
                    ),
                ]
            )
        elif isinstance(value, dict):
            blocks.append(report_table(["Field", "Value"], value.items()))
        else:
            blocks.append(f"**{cell(key.replace('_', ' '))}** · {cell(value)}")
    return blocks


def save_report(conn, uid, sid, title, scope, refs, current):
    sources = evidence_for(conn, uid, sid, refs, current)
    title, scope = clean(title), clean(scope)
    body = [
        f"# {cell(title)}",
        f"Requested scope · {cell(scope)}",
        "## Supporting evidence",
    ]
    for ref, item in sources.items():
        body.extend(
            [
                f"### {ref} · {cell(item['tool'])}",
                f"Result · {cell(item['status'])}",
                *report_data(item["data"]),
                "#### Source and scope",
                *report_data(item["evidence"]),
                *[cell(w) for w in item.get("warnings", [])],
            ]
        )
    body.extend(
        [
            "## Limitations",
            "Historical observation IDs identify rows. Source units and SOP applicability require verification.",
            "Recommendations require human review.",
        ]
    )
    markdown = "\n\n".join(body)
    report = one(
        conn,
        """INSERT INTO assistant.reports(user_id,session_id,title,body,citations)
        VALUES(:u,:s,:t,:b,CAST(:e AS jsonb)) RETURNING id""",
        dict(u=uid, s=sid, t=title, b=markdown, e=packed(sources)),
    )
    return {
        "report_id": str(report["id"]),
        "title": title,
        "evidence_refs": list(sources),
    }
