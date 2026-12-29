import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text

from app import models, realtime
from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import origin_allowed
from app.core.db import engine
from app.core.errors import TooManyRequests, register_error_handlers
from app.demo.accounts import DEMO_ACCOUNTS, DEMO_PASSWORD
from app.modules.analytics.router import router as analytics
from app.modules.audit.router import router as audit
from app.modules.community.router import router as community
from app.modules.dispatch.router import router as dispatch
from app.modules.geo.router import router as geo
from app.modules.geo.territory import router as territory
from app.modules.identity.router import router as identity
from app.modules.incidents.router import router as incidents
from app.modules.notifications.router import router as notifications
from app.modules.operations.router import router as operations
from app.modules.organizations.router import router as organizations
from app.modules.resources.router import router as resources
from app.modules.shifts.router import router as shifts

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

__all__ = ["app", "create_app", "models"]  # Importing models registers every table.

API_PREFIX = "/api/v1"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class DemoAccount(BaseModel):
    email: str
    role: str
    summary: str


class Meta(BaseModel):
    version: str
    demo_mode: bool
    demo_password: str | None
    demo_accounts: list[DemoAccount]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(realtime.hub.run())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CIVITAS API",
        version=settings.version,
        description="Municipal public safety and community operations management.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=lambda route: route.name,
    )
    register_error_handlers(app)

    @app.middleware("http")
    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = uuid.uuid7().hex
        refusal = await _refusal(request)
        response = refusal or await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    # The web client is served from the same origin (Nginx, or the Vite proxy in
    # development), so no CORS header is ever sent and browsers block other sites.
    api = APIRouter(prefix=API_PREFIX)

    @api.get("/meta", tags=["system"])
    async def meta() -> Meta:
        demo = settings.demo_mode
        return Meta(
            version=settings.version,
            demo_mode=demo,
            demo_password=DEMO_PASSWORD if demo else None,
            demo_accounts=[
                DemoAccount(email=account.email, role=account.role_name, summary=account.summary)
                for account in DEMO_ACCOUNTS
            ]
            if demo
            else [],
        )

    @api.get("/health", tags=["system"])
    async def health_check() -> dict[str, str]:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return {"status": "ok"}

    for router in (
        identity,
        organizations,
        operations,
        incidents,
        dispatch,
        resources,
        shifts,
        community,
        geo,
        territory,
        analytics,
        notifications,
        audit,
        realtime.router,
    ):
        api.include_router(router)
    app.include_router(api)
    return app


async def _refusal(request: Request) -> Response | None:
    """Reject cross-site writes and clients over the global limit."""
    if request.method not in SAFE_METHODS and not origin_allowed(request.headers.get("origin")):
        return JSONResponse(
            {"error": {"code": "bad_origin", "message": "Origen no permitido.", "details": None}},
            403,
        )
    client = request.client.host if request.client else "unknown"
    try:
        await ratelimit.hit(f"ip:{client}", get_settings().requests_per_minute)
    except TooManyRequests as error:
        return JSONResponse(
            {"error": {"code": error.code, "message": error.message, "details": None}}, 429
        )
    return None


app = create_app()
