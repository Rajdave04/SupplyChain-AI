import json

import httpx
import streamlit as st
from client import BASE, api, check, headers


def sources(items):
    for ref, item in items.items():
        with st.expander(f"{ref} · {item['tool']} · {item['status']}"):
            if "duration_ms" in item:
                st.caption(f"Tool duration · {item['duration_ms']} ms")
            for note in item["warnings"]:
                st.warning(note)
            st.json(item["evidence"])
            data = item["data"]
            if "columns" in data and "rows" in data:
                import pandas as pd

                st.dataframe(
                    pd.DataFrame(data["rows"], columns=data["columns"]), hide_index=True
                )
                if data.get("truncated"):
                    st.caption("Bounded result preview")
            else:
                st.json(data)


def paged_list(path, label):
    page = st.number_input(label + " page", 1, 20001, 1, key="page" + path)
    return api("GET", path, params={"offset": (page - 1) * 50})


def assistant():
    st.title("AI assistant")
    threads = paged_list("/api/chat/sessions", "Conversation")
    threads_by_id = {r["id"]: r["title"] for r in threads}
    active = st.session_state.pop("select_after_chat", None)
    if active:
        st.session_state["thread"] = active
        st.session_state.pop("authorize_report", None)
        threads_by_id.setdefault(active, "Current conversation")
    selected = st.selectbox(
        "Conversation",
        [None, *threads_by_id],
        format_func=lambda v: threads_by_id.get(v, "New conversation"),
        key="thread",
    )
    history = []
    if selected:
        history = api("GET", f"/api/chat/sessions/{selected}/messages")
        if len(history) == 40:
            older_pages = st.number_input(
                "Earlier history pages", 0, 1000, 0, key="older" + selected
            )
            for _ in range(older_pages):
                older = api(
                    "GET",
                    f"/api/chat/sessions/{selected}/messages",
                    params={"before": history[0]["id"]},
                )
                history = older + history
                if len(older) < 40:
                    break
        for row in history:
            with st.chat_message(row["role"]):
                st.text(row["content"])
                sources(row["citations"])
    allow = st.checkbox(
        "Allow saving a report from this request", value=False, key="authorize_report"
    )
    suggested = None
    if not history:
        st.caption("Start an investigation")
        for col, question in zip(
            st.columns(2),
            (
                "How many observations are High Risk?",
                "What does the SOP say about port congestion?",
            ),
        ):
            if col.button(question):
                suggested = question
    prompt = (
        st.chat_input("Ask about observations, policy or weather", max_chars=4000)
        or suggested
    )
    if prompt:
        with st.chat_message("user"):
            st.text(prompt)
        with st.status("Investigating…", expanded=True) as status:
            try:
                body = {
                    "session_id": selected,
                    "message": prompt,
                    "allow_report": allow,
                }
                with httpx.stream(
                    "POST",
                    BASE + "/api/chat/stream",
                    json=body,
                    headers=headers(),
                    timeout=150,
                ) as stream:
                    if stream.is_error:
                        stream.read()
                        check(stream)
                    final = None
                    for line in stream.iter_lines():
                        if not line:
                            continue
                        event = json.loads(line)
                        if event["event"] == "tool_started":
                            st.write("Running " + event["tool"])
                        elif event["event"] == "tool_finished":
                            st.write(
                                f"{event['tool']} · {event['status']} · {event['duration_ms']} ms"
                            )
                        elif event["event"] == "error":
                            st.error(event["detail"])
                            status.update(label="Request stopped", state="error")
                            return
                        elif event["event"] == "final":
                            final = event
                if not final:
                    raise ValueError
                status.update(label="Response saved", state="complete")
                st.session_state["select_after_chat"] = final["session_id"]
                st.rerun()
            except (httpx.HTTPError, ValueError):
                st.error(
                    "The response stream was interrupted. Reopen conversation history to check whether it was saved."
                )


def knowledge():
    st.title("Knowledge base")
    with st.form("upload", clear_on_submit=True):
        doc = st.file_uploader(
            "Policy document (up to 2 MiB)", type=["md", "txt", "pdf"]
        )
        version = st.text_input("Policy version", max_chars=40)
        if st.form_submit_button("Index document"):
            if not doc or not version.strip():
                st.error("Choose a document and enter its policy version.")
                st.stop()
            mime = {
                "md": "text/markdown",
                "txt": "text/plain",
                "pdf": "application/pdf",
            }[doc.name.rsplit(".", 1)[-1].lower()]
            result = api(
                "POST",
                "/api/documents/upload",
                files={"file": (doc.name, doc.getvalue(), mime)},
                data={"version": version},
            )
            st.success("Index status · " + result["status"])
    docs = paged_list("/api/documents", "Document")
    if docs:
        doc = st.selectbox(
            "Indexed document",
            docs,
            format_func=lambda d: f"{d['name']} · v{d['version']} · {'Active' if d['active'] else 'Archived'}",
        )
        st.json(doc)
        page = st.number_input(
            "Preview page",
            1,
            max(1, (doc["chunks"] + 9) // 10),
            key="preview" + doc["id"],
        )
        for chunk in api(
            "GET", "/api/documents/" + doc["id"], params={"offset": (page - 1) * 10}
        ):
            with st.expander(chunk["section"]):
                st.text(chunk["content"])
        confirm = st.checkbox(
            "Confirm permanent removal of this indexed version",
            key="remove" + doc["id"],
        )
        if st.button("Remove document", disabled=not confirm):
            api("DELETE", "/api/documents/" + doc["id"])
            st.rerun()
    else:
        st.info("No indexed documents on this page.")
    with st.form("search"):
        query = st.text_input("Test policy retrieval", max_chars=500)
        if st.form_submit_button("Search active policies"):
            if not query.strip():
                st.error("Enter a policy question.")
                st.stop()
            matches = api("POST", "/api/documents/search", json={"query": query})
            if matches:
                st.json(matches)
            else:
                st.info("No relevant policy section found.")


def reports():
    st.title("Reports")
    items = paged_list("/api/reports", "Report")
    if items:
        report = st.selectbox(
            "Saved report",
            items,
            format_func=lambda r: r["title"] + " · " + r["created_at"][:10],
        )
        full = api("GET", "/api/reports/" + report["id"])
        st.text(full["body"])
        st.download_button(
            "Download Markdown",
            full["body"],
            f"report-{report['id']}.md",
            "text/markdown",
        )
    else:
        st.info("No reports on this page. Generate one from conversation evidence.")
    conversations = api("GET", "/api/chat/sessions")
    if conversations:
        with st.expander("Create from conversation"):
            session = st.selectbox(
                "Source conversation", conversations, format_func=lambda v: v["title"]
            )
            recent = api("GET", "/api/chat/sessions/" + session["id"] + "/messages")
            available = {
                k: v["tool"] for row in recent for k, v in row["citations"].items()
            }
            refs = st.multiselect(
                "Evidence",
                list(available),
                max_selections=10,
                format_func=lambda r: r + " · " + available[r],
            )
            title = st.text_input("Report title", max_chars=120)
            scope = st.text_input(
                "Report scope", value="Selected conversation evidence", max_chars=300
            )
            if st.button("Save report", disabled=not refs or not title.strip()):
                api(
                    "POST",
                    "/api/reports/generate",
                    json={
                        "session_id": session["id"],
                        "evidence_refs": refs,
                        "title": title,
                        "scope": scope,
                    },
                )
                st.rerun()


def audit():
    st.title("Security & audit logs")
    c1, c2 = st.columns(2)
    start = c1.date_input("From (UTC)", value=None)
    end = c2.date_input("Through (UTC)", value=None)
    status = st.selectbox(
        "Event status",
        ["", "started", "ok", "empty", "partial", "error", "denied"],
        format_func=lambda x: x or "All statuses",
    )
    tool = st.text_input("Tool name")
    session = st.text_input("Conversation UUID")
    page = st.number_input("Audit page", 1, 20001, 1)
    params = {
        k: str(v)
        for k, v in dict(
            start=start, end=end, status=status, tool=tool, session=session
        ).items()
        if v
    }
    entries = api(
        "GET", "/api/audit/logs", params={**params, "offset": 50 * (page - 1)}
    )
    if entries:
        st.dataframe(entries, hide_index=True, width="stretch")
    else:
        st.info("No matching audit events.")


def settings():
    st.title("Session settings")
    data = api("GET", "/api/auth/me")
    health = api("GET", "/health")
    st.write("Backend · " + health["status"])
    st.write("Access · " + data["role"])
    st.write("Groq model · " + data["model"])
    st.write(
        "Groq credentials · " + ("Configured" if data["groq_configured"] else "Missing")
    )
