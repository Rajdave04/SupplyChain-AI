from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from backend import db, security
from backend.main import app
from backend.models import Identity
from scripts.ingest_legacy_data import ingest
from scripts.setup_database import setup


def pytest_addoption(parser):
    parser.addoption(
        "--live",
        action="store_true",
        help="Authorize read-only checks against configured external services",
    )


def pytest_collection_modifyitems(config, items):
    # Run opted-in service checks before the session-scoped local database fixture.
    items.sort(key=lambda item: "live" not in item.keywords)
    if not config.getoption("--live"):
        for item in items:
            if "live" in item.keywords:
                item.add_marker(
                    pytest.mark.skip(reason="external service access requires --live")
                )


@pytest.fixture(scope="session")
def local_db():
    """Create an isolated cluster. Never use the configured Supabase target."""
    import pgserver

    patch = pytest.MonkeyPatch()
    temporary = TemporaryDirectory(prefix="supplychain-test-")
    directory = Path(temporary.name) / "db"
    pg = pgserver.get_server(directory, cleanup_mode="stop")
    url = make_url(pg.get_uri()).set(drivername="postgresql+psycopg")
    assert url.host in ("127.0.0.1", "localhost", None)
    active_engines = []

    def local_engine(requested, **kwargs):
        assert requested.host == url.host and requested.port == url.port
        # Bundled local fixture uses a private loopback port or Unix socket, without TLS.
        pool = create_engine(requested.difference_update_query(["sslmode"]), **kwargs)
        active_engines.append(pool)
        return pool

    patch.setattr(db, "create_engine", local_engine)
    for key, role in {**db.ROLES, "MIGRATION_DATABASE_URL": url.username}.items():
        patch.setenv(
            key,
            url.set(username=role)
            .update_query_dict({"sslmode": "require"})
            .render_as_string(hide_password=False),
        )
    db.engine.cache_clear()
    try:
        with db.engine("MIGRATION_DATABASE_URL").begin() as conn:
            for role in ("authenticated", "anon", "service_role"):
                conn.exec_driver_sql("CREATE ROLE " + role)
            conn.exec_driver_sql("CREATE ROLE existing_login LOGIN")
            conn.exec_driver_sql("CREATE SCHEMA auth")
            conn.exec_driver_sql("CREATE TABLE auth.users(id uuid PRIMARY KEY)")
        assert setup() == "Migration installed."
        assert setup() == "Migration already installed."
        assert ingest()["rows"] == 32065
        assert ingest() == "CSV already loaded."
        yield
    finally:
        for pool in active_engines:
            pool.dispose()
        db.engine.cache_clear()
        patch.undo()
        pg.cleanup()
        temporary.cleanup()


@pytest.fixture
def users(local_db):
    values = [Identity(id=uuid4(), role=r) for r in ("admin", "analyst", "analyst")]
    with db.engine("MIGRATION_DATABASE_URL").begin() as conn:
        for v in values:
            conn.execute(text("INSERT INTO auth.users VALUES (:id)"), {"id": v.id})
            conn.execute(
                text("INSERT INTO assistant.profiles VALUES (:id,:r)"),
                {"id": v.id, "r": v.role},
            )
    return values


@pytest.fixture
def client(users, monkeypatch):
    tokens = {str(i): u for i, u in enumerate(users)}

    def auth_request(method, path, headers):
        token = headers["Authorization"].split()[-1]
        if token not in tokens:
            from backend.config import ServiceError

            raise ServiceError("Invalid session.", 401, "unauthorized")
        return {"id": str(tokens[token].id)}

    monkeypatch.setattr(security, "auth_request", auth_request)
    with TestClient(app) as c:
        yield c


def auth(i=1):
    return {"Authorization": "Bearer " + str(i)}
