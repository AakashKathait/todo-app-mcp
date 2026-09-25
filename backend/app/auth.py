"""Who is asking: Supabase Auth access tokens, turned into Members.

The REST router depends on `current_member` for every Task call, so a request
without a valid token, or from someone who is not a Member, never reaches the
service layer. The MCP endpoint sits behind `McpAuthGate`, which checks the
same tokens: Claude gets them from Supabase Auth's OAuth server, signing in as
a Member. See ADR 0001.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from sqlalchemy.ext.asyncio import AsyncSession

from app import service
from app.config import get_settings
from app.context import Context, Source, make_context
from app.db import get_session
from app.models import Member
from app.schemas import Identity

# Supabase access tokens are issued to this audience.
_AUDIENCE = "authenticated"


class InvalidToken(Exception):
    pass


class TokenVerifier:
    """Checks a Supabase access token and says whose it is."""

    def __init__(self, supabase_url: str, jwt_secret: str = "") -> None:
        base = supabase_url.rstrip("/")
        self.issuer = f"{base}/auth/v1"
        self._secret = jwt_secret
        # Keys are cached; the endpoint is only hit on first use and when a
        # token names a key the cache hasn't seen (i.e. after a rotation).
        self._jwks = jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", cache_keys=True)

    def identity(self, token: str) -> Identity:
        claims = self.claims(token)
        return Identity(auth_user_id=claims["sub"], email=claims.get("email", ""))

    def claims(self, token: str) -> dict[str, Any]:
        """The verified claims of a Supabase access token (a web session's or an OAuth client's)."""
        try:
            algorithm = jwt.get_unverified_header(token).get("alg")
            if algorithm == "HS256":
                if not self._secret:
                    raise InvalidToken("HS256 token, but no SUPABASE_JWT_SECRET is configured")
                key: object = self._secret
            else:
                key = self._jwks.get_signing_key_from_jwt(token).key
            return jwt.decode(
                token,
                key,
                algorithms=["ES256", "RS256", "HS256"],
                audience=_AUDIENCE,
                issuer=self.issuer,
                options={"require": ["sub", "exp"]},
            )
        except (jwt.PyJWTError, InvalidToken) as exc:
            raise InvalidToken(str(exc)) from exc


@lru_cache
def get_verifier() -> TokenVerifier:
    settings = get_settings()
    return TokenVerifier(settings.supabase_url, settings.supabase_jwt_secret)


_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


# A plain `def` on purpose: FastAPI runs it in a worker thread, so the
# occasional (blocking) signing-key fetch never stalls the event loop.
def current_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_verifier)],
) -> Identity:
    if credentials is None:
        raise _unauthorized("Sign in first.")
    try:
        return verifier.identity(credentials.credentials)
    except InvalidToken as exc:
        raise _unauthorized("Your session is invalid or has expired. Sign in again.") from exc


IdentityDep = Annotated[Identity, Depends(current_identity)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def current_member(session: SessionDep, identity: IdentityDep) -> Member:
    try:
        return await service.member_for(session, make_context(Source.web), identity.auth_user_id)
    except service.NotAMember as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc


MemberDep = Annotated[Member, Depends(current_member)]


def web_context(member: MemberDep) -> Context:
    return make_context(Source.web, actor=member)


ContextDep = Annotated[Context, Depends(web_context)]


# ---------------------------------------------------------------------------
# MCP endpoint (OAuth resource server)
# ---------------------------------------------------------------------------
METADATA_PATH = "/.well-known/oauth-protected-resource"


def _headers(scope: Scope) -> dict[str, str]:
    return {key.decode().lower(): value.decode() for key, value in scope.get("headers") or []}


def public_base_url(scope: Scope) -> str:
    """This app's external origin: PUBLIC_URL, else what the proxy says, else the Host header."""
    configured = get_settings().public_url
    if configured:
        return configured.rstrip("/")
    headers = _headers(scope)
    scheme = headers.get("x-forwarded-proto", scope.get("scheme", "http")).split(",")[0].strip()
    host = headers.get("x-forwarded-host", headers.get("host", "localhost")).split(",")[0].strip()
    return f"{scheme}://{host}"


def protected_resource_metadata(request: Request) -> JSONResponse:
    """RFC 9728: tells an MCP client which authorization server issues tokens for /mcp."""
    base = public_base_url(request.scope)
    return JSONResponse(
        {
            "resource": f"{base}{get_settings().mcp_path}",
            "authorization_servers": [get_verifier().issuer],
            "bearer_methods_supported": ["header"],
            "resource_name": "Task Management",
        }
    )


class McpAuthGate:
    """Admits MCP requests carrying a valid Supabase access token.

    Anything else gets a 401 whose `WWW-Authenticate` points at the protected
    resource metadata, which is how a client like Claude discovers where to
    sign in. Membership is checked per tool call, where a readable error can
    reach the model.
    """

    def __init__(self, app: ASGIApp) -> None:
        # Leaves the accepted token where the tools read it (see mcp_server._access_token).
        self.app = AuthContextMiddleware(app)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scheme, _, token = _headers(scope).get("authorization", "").partition(" ")

        if scheme.lower() != "bearer" or not token:
            await self._challenge(scope, receive, send, error=None)
            return
        try:
            # The first check may fetch signing keys, which blocks; keep it off the event loop.
            claims = await anyio.to_thread.run_sync(get_verifier().claims, token)
        except InvalidToken:
            await self._challenge(scope, receive, send, error="invalid_token")
            return

        scope["user"] = AuthenticatedUser(
            AccessToken(
                token=token,
                client_id=str(claims.get("client_id", "supabase")),
                scopes=str(claims.get("scope", "")).split(),
                expires_at=claims.get("exp"),
                subject=claims["sub"],
                claims={"iss": claims.get("iss")},
            )
        )
        await self.app(scope, receive, send)

    async def _challenge(self, scope: Scope, receive: Receive, send: Send, error: str | None) -> None:
        metadata = f"{public_base_url(scope)}{METADATA_PATH}{get_settings().mcp_path}"
        challenge = f'Bearer resource_metadata="{metadata}"'
        if error:
            challenge += f', error="{error}"'
        response = JSONResponse(
            {"error": error or "unauthorized", "detail": "Sign in to use this MCP server."},
            status_code=401,
            headers={"WWW-Authenticate": challenge},
        )
        await response(scope, receive, send)
