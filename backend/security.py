import re
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock
from time import monotonic
from uuid import UUID

import httpx
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field, SecretStr

from backend.config import ServiceError, setting
from backend.db import engine, rows
from backend.models import Identity, Input

bearer = HTTPBearer(auto_error=False)
slots = BoundedSemaphore(4)
lock = Lock()
recent = {}


def throttle(key, maximum, seconds=60):
    now = monotonic()
    with lock:
        expired = [k for k, ts in recent.items() if now - ts[-1] >= seconds]
        for k in expired:
            del recent[k]
        hits = [t for t in recent.get(key, ()) if now - t < seconds]
        if len(hits) >= maximum:
            raise ServiceError(
                "Request limit reached. Try again shortly.", 429, "rate_limit"
            )
        recent[key] = [*hits, now]


@contextmanager
def capacity():
    if not slots.acquire(blocking=False):
        raise ServiceError("All processing slots are busy.", 429, "busy")
    try:
        yield
    finally:
        slots.release()


class Login(Input):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=512)


def auth_request(method, path, **kwargs):
    base = setting("SUPABASE_URL").rstrip("/")
    if not base.startswith("https://"):
        raise ServiceError("Supabase Auth requires HTTPS.")
    headers = {
        "apikey": setting("SUPABASE_PUBLISHABLE_KEY"),
        **kwargs.pop("headers", {}),
    }
    try:
        response = httpx.request(
            method, base + "/auth/v1/" + path, headers=headers, timeout=7, **kwargs
        )
        if response.status_code in (400, 401, 403, 422):
            raise ServiceError(
                "Sign-in credentials or session are invalid.", 401, "unauthorized"
            )
        response.raise_for_status()
        return response.json() if response.content else {}
    except (httpx.HTTPError, ValueError):
        raise ServiceError("Authentication service unavailable.") from None


def verified(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise ServiceError("Sign in to continue.", 401, "unauthorized")
    info = auth_request(
        "GET", "user", headers={"Authorization": "Bearer " + credentials.credentials}
    )
    try:
        uid = UUID(info["id"])
    except (KeyError, ValueError, TypeError):
        raise ServiceError(
            "Invalid authentication response.", 401, "unauthorized"
        ) from None
    with engine().connect() as conn:
        profiles = rows(
            conn, "SELECT role FROM assistant.profiles WHERE user_id=:id", {"id": uid}
        )
    if not profiles:
        raise ServiceError(
            "An administrator must provision your profile.", 403, "forbidden"
        )
    return Identity(id=uid, role=profiles[0]["role"])


def admin(user=Depends(verified)):
    if user.role != "admin":
        from backend.store import audit

        audit(user.id, "admin_access", "denied")
        raise ServiceError("Administrator access required.", 403, "forbidden")
    return user


def clean(value):
    value = re.sub(r"(?is)<think(?:ing)?>.*?(?:</think(?:ing)?>|$)", "", value)
    value = re.sub(
        r"(?i)(?:postgres(?:ql)?(?:\+psycopg)?://|https?://[^/\s]+:[^/\s]+@)\S+|\b(?:gsk_|sb_secret_|sk-)[\w-]+|\beyJ[\w-]+\.[\w-]+\.[\w-]+",
        "[redacted]",
        value,
    )
    return re.sub(
        r"(?i)\b(password|api[_-]?key|authorization|token|secret)\s*[:=]\s*(?:bearer\s+)?[^\s,;]+",
        r"\1=[redacted]",
        value,
    )
