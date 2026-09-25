"""The MCP endpoint's front door: refuse strangers, and tell them where to sign in.

Checking a real token is Supabase's signing keys' job and isn't tested here;
these cover what an MCP client sees before it has one.
"""

from __future__ import annotations

import httpx2

from app.config import get_settings
from app.main import app

_HANDSHAKE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


def _client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://testserver")


async def test_an_mcp_request_without_a_token_is_refused_and_pointed_at_the_metadata():
    async with _client() as client:
        response = await client.post(
            "/mcp", json=_HANDSHAKE, headers={"accept": "application/json, text/event-stream"}
        )

    assert response.status_code == 401
    challenge = response.headers["www-authenticate"]
    assert challenge.startswith("Bearer ")
    assert 'resource_metadata="http://testserver/.well-known/oauth-protected-resource/mcp"' in challenge
    assert "result" not in response.text


async def test_an_mcp_request_with_a_bad_token_is_refused():
    async with _client() as client:
        response = await client.post(
            "/mcp",
            json=_HANDSHAKE,
            headers={"accept": "application/json, text/event-stream", "authorization": "Bearer nonsense"},
        )

    assert response.status_code == 401
    assert 'error="invalid_token"' in response.headers["www-authenticate"]


async def test_the_protected_resource_metadata_names_supabase_auth():
    async with _client() as client:
        response = await client.get("/.well-known/oauth-protected-resource/mcp")

    assert response.status_code == 200
    body = response.json()
    assert body["resource"] == "http://testserver/mcp"
    assert body["authorization_servers"] == [f"{get_settings().supabase_url.rstrip('/')}/auth/v1"]
