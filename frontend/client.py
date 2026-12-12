import os

import httpx
import streamlit as st

BASE = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")


def headers():
    token = st.session_state.get("token")
    return {"Authorization": "Bearer " + token} if token else {}


def check(response):
    if response.status_code == 401 and st.session_state.get("token"):
        st.session_state.clear()
        st.session_state["notice"] = "Your session expired. Sign in again."
        st.rerun()
    if response.is_error:
        try:
            detail = response.json()["detail"]
        except (KeyError, ValueError):
            detail = "The service could not complete this request."
        st.error(detail)
        st.stop()


def api(method, path, *, binary=False, **kwargs):
    try:
        response = httpx.request(
            method, BASE + path, headers=headers(), timeout=150, **kwargs
        )
        check(response)
        return response.content if binary else response.json()
    except httpx.HTTPError:
        st.error("Could not reach the backend. Check the API address and service.")
        st.stop()
