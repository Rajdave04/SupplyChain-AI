import logging
import os
from datetime import date

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.analytics import dashboard
from backend.api import router
from backend.config import ServiceError, groq_model
from backend.models import Filters, Risk
from backend.security import Login, auth_request, bearer, throttle, verified

dev = os.getenv("APP_ENV", "development") == "development"
app = FastAPI(
    title="SupplyChain AI",
    docs_url="/docs" if dev else None,
    redoc_url=None,
    openapi_url="/openapi.json" if dev else None,
)
app.include_router(router)


class RequestSizeLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        maximum = (
            2 * 1024 * 1024 + 16384
            if scope["path"] == "/api/documents/upload"
            else 65536
        )
        payload = bytearray()
        while True:
            packet = await receive()
            if packet["type"] == "http.disconnect":
                return
            payload.extend(packet.get("body", b""))
            if len(payload) > maximum:
                return await JSONResponse(
                    {"detail": "Request body exceeds size limit."}, 413
                )(scope, receive, send)
            if not packet.get("more_body"):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(payload), "more_body": False}

        return await self.app(scope, replay, send)


app.add_middleware(RequestSizeLimit)


@app.exception_handler(ServiceError)
async def handled(_request, exc):
    return JSONResponse(
        {"detail": exc.message, "code": exc.code}, status_code=exc.status
    )


@app.exception_handler(RequestValidationError)
async def invalid(_request, _exc):
    return JSONResponse(
        {"detail": "Invalid request fields.", "code": "invalid_input"}, status_code=422
    )


@app.exception_handler(SQLAlchemyError)
async def database_error(_request, _exc):
    return JSONResponse(
        {
            "detail": "Database unavailable or configuration incomplete.",
            "code": "database",
        },
        status_code=503,
    )


@app.middleware("http")
async def safe_errors(request, call_next):
    try:
        response = await call_next(request)
    except Exception as exc:
        logging.getLogger("supplychain").error(
            "Request failed (%s)", type(exc).__name__
        )
        response = JSONResponse(
            {"detail": "Request could not be completed.", "code": "internal"},
            status_code=500,
        )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"service": "SupplyChain AI", "status": "ready"}


@app.post("/api/auth/login")
def login(data: Login, request: Request):
    throttle(("login", request.client.host if request.client else "local"), 12)
    result = auth_request(
        "POST",
        "token?grant_type=password",
        json={"email": data.email, "password": data.password.get_secret_value()},
    )
    return {"access_token": result["access_token"], "expires_in": result["expires_in"]}


@app.post("/api/auth/logout")
def logout(credentials=Depends(bearer)):
    if credentials:
        auth_request(
            "POST",
            "logout?scope=local",
            headers={"Authorization": "Bearer " + credentials.credentials},
        )
    return {"signed_out": True}


@app.get("/api/auth/me")
def me(user=Depends(verified)):
    return {
        "role": user.role,
        "model": groq_model(),
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
    }


@app.get("/api/analytics/{module}")
def analytics(
    module: str,
    start: date | None = None,
    end: date | None = None,
    risk: Risk | None = None,
    page: int = Query(1, ge=1, le=100000),
    sort: str = "record_id",
    descending: bool = False,
    distribution: str | None = None,
    user=Depends(verified),
):
    if start and end and start > end:
        raise ServiceError("Start date exceeds end date.", 422, "invalid_input")
    return dashboard(
        module,
        Filters(start=start, end=end, risk=risk),
        page,
        sort,
        descending,
        distribution,
    )
