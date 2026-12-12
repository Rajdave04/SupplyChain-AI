import streamlit as st
import workspace
from client import api
from dashboard import PAGES, show

st.set_page_config(
    page_title="SupplyChain AI",
    page_icon=":material/hub:",
    layout="wide" if st.session_state.get("token") else "centered",
)
if not st.session_state.get("token"):
    st.title("SupplyChain AI")
    st.caption("Historical logistics analytics")
    if notice := st.session_state.pop("notice", None):
        st.info(notice)
    with st.form("login", clear_on_submit=True):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            result = api(
                "POST", "/api/auth/login", json={"email": email, "password": password}
            )
            st.session_state["token"] = result["access_token"]
            st.rerun()
    st.stop()

st.sidebar.title("SupplyChain AI")


def signout():
    try:
        api("POST", "/api/auth/logout")
    finally:
        st.session_state.clear()


def page_for(key):
    return st.Page(lambda: show(key), title=PAGES[key], url_path=key)


st.sidebar.button("Sign out", on_click=signout)
profile = api("GET", "/api/auth/me")
navigation = {
    "Intelligence": [
        page_for("overview"),
        st.Page(workspace.assistant, title="AI assistant"),
    ],
    "Operations": [page_for(key) for key in PAGES if key != "overview"],
    "Workspace": [
        st.Page(workspace.reports, title="Reports"),
        st.Page(workspace.settings, title="Session settings"),
    ],
}
if profile["role"] == "admin":
    navigation["Administration"] = [
        st.Page(workspace.knowledge, title="Knowledge base"),
        st.Page(workspace.audit, title="Security & audit logs"),
    ]
st.navigation(navigation).run()
