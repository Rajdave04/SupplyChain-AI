import asyncio
import csv
import io
from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import Field
from sqlalchemy import text

from backend import agent, rag, store
from backend.catalog import VIEW
from backend.config import ServiceError
from backend.db import advisory_lock, engine, one, rows
from backend.models import ChatInput, Filters, Input, ReportInput
from backend.security import admin, capacity, throttle, verified
from backend.weather import conditions

router = APIRouter(prefix="/api")
Offset = Query(default=0, ge=0, le=1000000)


@router.post("/exports/observations")
def export_csv(filters: Filters, user=Depends(verified)):
    throttle(("export", user.id), 6)
    where, args = filters.where()
    with capacity(), engine().connect() as conn, io.StringIO(newline="") as output:
        records = conn.execute(
            text(f"SELECT * FROM {VIEW}{where} ORDER BY record_id"), args
        )
        writer = csv.writer(output)
        writer.writerow(records.keys())
        writer.writerows(records)
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=observations.csv"},
        )


@router.get("/weather")
def weather(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    mode: Literal["historical", "current"] = "historical",
    day: date | None = None,
    user=Depends(verified),
):
    throttle(("weather", user.id), 20)
    with capacity():
        data, source = conditions(latitude, longitude, mode, day)
    return {"data": data, "source": source}


@router.get("/chat/sessions")
def sessions(offset: int = Offset, user=Depends(verified)):
    return store.sessions(user.id, offset)


@router.get("/chat/sessions/{sid}/messages")
def history(sid: UUID, before: int | None = Query(None, gt=0), user=Depends(verified)):
    with engine().connect() as conn:
        return store.messages(conn, user.id, sid, before=before)


@router.post("/chat")
def chat(data: ChatInput, user=Depends(verified)):
    for event in agent.events(data, user):
        if event["event"] == "final":
            return event


@router.post("/chat/stream")
def stream(data: ChatInput, user=Depends(verified)):
    async def body():
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()

        def deliver(item):
            loop.call_soon_threadsafe(queue.put_nowait, item)

        def produce():
            try:
                for event in agent.events(data, user):
                    deliver(event)
            except ServiceError as exc:
                deliver({"event": "error", "detail": exc.message, "code": exc.code})
            except Exception:
                deliver(
                    {
                        "event": "error",
                        "detail": "Chat could not be saved.",
                        "code": "chat_failed",
                    }
                )
            finally:
                deliver(None)

        task = asyncio.create_task(asyncio.to_thread(produce))
        try:
            while (event := await queue.get()) is not None:
                yield store.packed(event) + "\n"
        finally:
            await asyncio.shield(task)

    return StreamingResponse(
        body(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


@router.get("/documents")
def documents(offset: int = Offset, user=Depends(admin)):
    with engine().connect() as conn:
        return rows(
            conn,
            """SELECT d.id,d.name,d.version,d.content_hash,d.active,d.created_at,d.model,count(c.id) AS chunks
            FROM assistant.documents d LEFT JOIN assistant.document_chunks c ON c.document_id=d.id
            GROUP BY d.id ORDER BY d.created_at DESC,d.id LIMIT 50 OFFSET :o""",
            {"o": offset},
        )


@router.post("/documents/upload")
def upload(
    file: UploadFile = File(...),
    version: str = Form(min_length=1, max_length=40, pattern=r"^[\w .-]+$"),
    user=Depends(admin),
):
    throttle(("upload", user.id), 6)
    rid = uuid4()
    store.audit(user.id, "document_upload", "started", request_id=rid)
    with capacity():
        try:
            result = rag.index(
                file.filename or "",
                version,
                file.file.read(rag.MAX_BYTES + 1),
                file.content_type,
                user.id,
            )
        except Exception:
            store.audit(user.id, "document_upload", "error", request_id=rid)
            raise
    store.audit(
        user.id,
        "document_upload",
        "ok",
        request_id=rid,
        summary={"status": result["status"]},
    )
    return result


class Search(Input):
    query: str = Field(min_length=1, max_length=500)


@router.post("/documents/search")
def search(data: Search, user=Depends(admin)):
    throttle(("retrieval", user.id), 30)
    with capacity():
        return rag.retrieve(data.query)


@router.get("/documents/{doc_id}")
def preview(doc_id: UUID, offset: int = Offset, user=Depends(admin)):
    with engine().connect() as conn:
        one(conn, "SELECT id FROM assistant.documents WHERE id=:id", {"id": doc_id})
        return rows(
            conn,
            """SELECT section,page_number,content FROM assistant.document_chunks WHERE document_id=:id
                    ORDER BY chunk_index LIMIT 10 OFFSET :o""",
            {"id": doc_id, "o": offset},
        )


@router.delete("/documents/{doc_id}")
def remove(doc_id: UUID, user=Depends(admin)):
    rid = uuid4()
    store.audit(
        user.id,
        "document_removal",
        "started",
        request_id=rid,
        summary={"document": str(doc_id)},
    )
    with engine().begin() as conn:
        advisory_lock(conn, "supplychain-document-catalog")
        one(
            conn,
            "DELETE FROM assistant.documents WHERE id=:id RETURNING id",
            {"id": doc_id},
        )
        store.audit(
            user.id,
            "document_removal_authorized",
            "ok",
            request_id=rid,
            summary={"document": str(doc_id)},
        )
    return {"removed": str(doc_id)}


@router.post("/reports/generate")
def generate(data: ReportInput, user=Depends(verified)):
    rid = uuid4()
    with engine().begin() as conn:
        store.owned(conn, user.id, data.session_id)
        store.audit(
            user.id,
            "report_requested",
            "started",
            request_id=rid,
            session=data.session_id,
        )
        report = store.save_report(
            conn,
            user.id,
            data.session_id,
            data.title,
            data.scope,
            data.evidence_refs,
            {},
        )
    return report


@router.get("/reports")
def reports(offset: int = Offset, user=Depends(verified)):
    with engine().connect() as conn:
        return rows(
            conn,
            "SELECT id,title,created_at,session_id FROM assistant.reports WHERE user_id=:u ORDER BY created_at DESC,id LIMIT 50 OFFSET :o",
            {"u": user.id, "o": offset},
        )


@router.get("/reports/{report_id}")
def report(report_id: UUID, user=Depends(verified)):
    with engine().connect() as conn:
        return one(
            conn,
            "SELECT id,title,body,citations FROM assistant.reports WHERE id=:id AND user_id=:u",
            {"id": report_id, "u": user.id},
        )


@router.get("/audit/logs")
def audit_logs(
    start: date | None = None,
    end: date | None = None,
    status: str | None = Query(None, max_length=30),
    tool: str | None = Query(None, max_length=64),
    session: UUID | None = None,
    offset: int = Offset,
    user=Depends(admin),
):
    parts, params = [], {"o": offset}
    if start and end and start > end:
        raise ServiceError("Start date exceeds end date.", 422, "invalid_input")
    for key, expr, value in (
        ("start", "created_at >= CAST(:start AS date) AT TIME ZONE 'UTC'", start),
        ("end", "created_at < (CAST(:end AS date)+1) AT TIME ZONE 'UTC'", end),
        ("status", "status=:status", status),
        ("tool", "tool_name=:tool", tool),
        ("session", "session_id=:session", session),
    ):
        if value is not None:
            parts.append(expr)
            params[key] = value
    where = " WHERE " + " AND ".join(parts) if parts else ""
    store.audit(user.id, "audit_view", "ok")
    with engine().connect() as conn:
        return rows(
            conn,
            """SELECT created_at,request_id,session_id,event,tool_name,status,duration_ms,summary
            FROM assistant.agent_audit_logs"""
            + where
            + " ORDER BY created_at DESC,id LIMIT 50 OFFSET :o",
            params,
        )
