from pathlib import Path

from streamlit.testing.v1 import AppTest

from backend import main
from tests.conftest import auth


def test_signin_dashboard_and_admin_views(client, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "frontend"))
    import client as ui_client

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, url.removeprefix(ui_client.BASE), **kwargs)

    monkeypatch.setattr(ui_client.httpx, "request", request)
    monkeypatch.setattr(
        main, "auth_request", lambda *a, **k: {"access_token": "0", "expires_in": 3600}
    )
    app = AppTest.from_file(str(root / "frontend/app.py"), default_timeout=25).run()
    assert not app.exception
    app.text_input[0].input("analyst@example.test")
    app.text_input[1].input("test-password")
    app.button[0].click().run()
    assert not app.exception
    assert any(m.label == "Observations" and m.value == "32,065" for m in app.metric)
    app.selectbox(key="risk_filter").select("Low Risk").run()
    assert any(m.label == "Observations" and m.value == "3,110" for m in app.metric)
    next(b for b in app.button if b.label == "Prepare filtered CSV").click().run()
    assert app.get("download_button")
    next(b for b in app.button if b.label == "Reset filters").click().run()
    assert any(m.label == "Observations" and m.value == "32,065" for m in app.metric)
    next(b for b in app.button if b.label == "Sign out").click().run()
    assert "token" not in app.session_state and "export" not in app.session_state
    for view in ("knowledge", "reports", "audit", "assistant", "settings"):
        screen = AppTest.from_string(
            "import streamlit as st\nfrom workspace import "
            + view
            + "\nst.session_state.token='0'\n"
            + view
            + "()"
        ).run(timeout=20)
        assert not screen.exception, view


def test_transportation_map(client, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "frontend"))
    import dashboard

    def call(method, path, params):
        return client.request(method, path, params=params, headers=auth()).json()

    monkeypatch.setattr(dashboard, "api", call)
    screen = AppTest.from_string(
        "from dashboard import show\nshow('transportation')"
    ).run(timeout=25)
    assert not screen.exception
    assert screen.get("deck_gl_json_chart")
    assert any("Open-Meteo" in b.label for b in screen.button)
