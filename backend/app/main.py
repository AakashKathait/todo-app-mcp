"""FastAPI application: REST API for the web UI + MCP server for Claude.

Both live in one process on one port, so a single tunnel or deployment exposes
the app and the connector together.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.engine import make_url
from starlette.responses import JSONResponse
from starlette.routing import Route

from app import db, service
from app.auth import METADATA_PATH, McpAuthGate, protected_resource_metadata
from app.config import get_settings
from app.context import runtime
from app.mcp_server import mcp
from app.mail import SupabaseMailer
from app.realtime import BroadcastPublisher
from app.routers import comments, invitations, me, members, notifications, projects, tasks

logger = logging.getLogger("task-manager")
settings = get_settings()

# Set at import rather than in the lifespan, which some serverless hosts skip.
if settings.supabase_secret_key:
    runtime.publisher = BroadcastPublisher(settings.supabase_url, settings.supabase_secret_key)
    runtime.mailer = SupabaseMailer(settings.supabase_url, settings.supabase_secret_key)
else:
    logger.warning("SUPABASE_SECRET_KEY is not set — no live updates, and invitations won't be emailed")


# ---------------------------------------------------------------------------
# MCP endpoint
# ---------------------------------------------------------------------------
def _transport_security() -> TransportSecuritySettings:
    """DNS-rebinding protection for the MCP endpoint.

    Off unless MCP_ALLOWED_HOSTS is set, because tunnel hostnames change every
    time you restart ngrok and a rejected Host header looks like a broken
    connector. Set it once you have a stable domain.
    """
    if not settings.mcp_allowed_hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", *settings.mcp_allowed_hosts],
        allowed_origins=[
            "http://127.0.0.1:*",
            "http://localhost:*",
            *(f"https://{host}" for host in settings.mcp_allowed_hosts),
        ],
    )


def _build_mcp_asgi_app():
    """Create the Streamable HTTP ASGI app for the MCP server.

    `streamable_http_app()` is what constructs the session manager, so it has to
    be called even though we register the inner ASGI app on our own router: a
    Starlette Mount would answer on `/mcp/` and redirect `/mcp`, and connector
    URLs are written without the trailing slash.
    """
    mcp.streamable_http_app(
        streamable_http_path=settings.mcp_path,
        # Stateless: every POST carries everything needed to serve it, so a
        # follow-up call landing on a different instance still works. Costs the
        # server->client notification channel, which none of these tools use.
        stateless_http=settings.serverless,
        json_response=settings.serverless,
        transport_security=_transport_security(),
        host="0.0.0.0",
    )
    return McpAuthGate(StreamableHTTPASGIApp(mcp.session_manager))


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------
def _database_target() -> str:
    """host:port/database from DATABASE_URL, credentials removed."""
    try:
        url = make_url(settings.database_url)
    except Exception:
        return "unparseable DATABASE_URL"

    if url.host is None:
        return "no host in DATABASE_URL"
    return f"{url.host}:{url.port or 5432}/{url.database or '?'}"


def _scrub(text: str) -> str:
    """Keep a driver message from echoing the password back over HTTP.

    Only substrings long enough to actually be a password are replaced: a short
    one would match ordinary words in the message and mangle it into
    nonsense ("servname ***rovided"), which costs more than it protects.
    """
    try:
        password = make_url(settings.database_url).password
    except Exception:
        return text

    if not password or len(password) < 6:
        return text
    return text.replace(password, "***")


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if settings.next_public_guest_only:
        yield
        return
    try:
        await db.ping()
        logger.info("database reachable")
    except Exception as exc:
        # Almost always a placeholder or mistyped DATABASE_URL. Show the driver's
        # one-line reason rather than a 40-frame SQLAlchemy traceback; the full
        # thing is still available at debug level.
        cause = exc.__cause__ or exc
        reason = str(cause).strip().splitlines()[0] if str(cause).strip() else type(cause).__name__
        logger.error("database unreachable: %s", reason)
        logger.error("check DATABASE_URL in backend/.env — the API will start, but task endpoints will fail")
        logger.debug("database connection failed", exc_info=True)

    # The MCP session manager owns the per-session task group; mounting the ASGI
    # app ourselves means we have to run it ourselves too.
    async with mcp.session_manager.run():
        logger.info("MCP server listening on %s", settings.mcp_path)
        yield

    await db.dispose()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
mcp_asgi_app = _build_mcp_asgi_app()

app = FastAPI(
    title="Task Manager",
    description="REST API for the Next.js UI, plus an MCP server for Claude connectors.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "mcp-session-id"],
)

if settings.next_public_guest_only:
    # The public sample board makes no API calls. Never use local development
    # defaults or advertise a working OAuth service when the database is absent.
    @app.middleware("http")
    async def guest_mode(request: Request, call_next):
        if request.url.path == "/health" and request.method == "GET":
            return JSONResponse({"status": "guest_only", "database": "disabled", "mcp": "disabled"})
        return JSONResponse(
            {"detail": "Workspace and MCP access are disabled for this guest demo."},
            status_code=503,
            headers={"Cache-Control": "no-store"},
        )


# The service's three kinds of refusal, mapped once for every route.
_REFUSALS = {service.NotFound: 404, service.NotPermitted: 403, service.RuleViolated: 409}


def _refusal_status(exc: Exception) -> int:
    return next(code for kind, code in _REFUSALS.items() if isinstance(exc, kind))


async def _refused(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=_refusal_status(exc))


for _kind in _REFUSALS:
    app.add_exception_handler(_kind, _refused)

app.include_router(me.router)
app.include_router(invitations.router)
app.include_router(members.router)
app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(comments.router)
app.include_router(notifications.router)

# Registered directly (not mounted) so the connector URL is exactly `/mcp`.
app.router.routes.append(
    Route(
        settings.mcp_path,
        endpoint=mcp_asgi_app,
        methods=["GET", "POST", "DELETE"],
    )
)

# Where an MCP client learns to sign in through Supabase Auth (RFC 9728). The
# path-suffixed form is the spec's; the bare one is for clients that skip it.
for path in (f"{METADATA_PATH}{settings.mcp_path}", METADATA_PATH):
    app.router.routes.append(Route(path, endpoint=protected_resource_metadata, methods=["GET"]))


@app.get("/health", tags=["meta"])
async def health() -> dict[str, object]:
    """Liveness plus a database round-trip.

    On a failure this reports where it tried to connect and what the driver said,
    with credentials stripped. A deployed app that only says "down" leaves you
    guessing between a wrong host, a bad password and a missing table.
    """
    database_ok = True
    reason: str | None = None
    try:
        await db.ping()
    except Exception as exc:
        database_ok = False
        cause = exc.__cause__ or exc
        text = str(cause).strip().splitlines()
        reason = _scrub(text[0]) if text else type(cause).__name__

    payload: dict[str, object] = {
        "status": "ok" if database_ok else "degraded",
        "database": "up" if database_ok else "down",
        "database_target": _database_target(),
        "mcp_endpoint": settings.mcp_path,
        "mcp_auth": "oauth",
        "mode": "serverless" if settings.serverless else "server",
    }
    if reason:
        payload["database_error"] = reason
    return payload


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    return {
        "name": "Task Manager",
        "docs": "/docs",
        "rest_api": "/api/tasks",
        "mcp": settings.mcp_path,
    }
