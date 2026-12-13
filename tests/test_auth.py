import httpx
import pytest

from server import _BearerAuth


async def _ok_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


async def _status(app, headers=None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        return await c.get("/mcp", headers=headers or {})


async def test_valid_token_passes():
    r = await _status(_BearerAuth(_ok_app, "tok"), {"Authorization": "Bearer tok"})
    assert r.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nope"}, {"Authorization": "tok"}, {"Authorization": "Bearer tok "}],
)
async def test_bad_or_missing_token_rejected(headers):
    r = await _status(_BearerAuth(_ok_app, "tok"), headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


async def test_empty_token_fails_closed():
    r = await _status(_BearerAuth(_ok_app, ""), {"Authorization": "Bearer "})
    assert r.status_code == 401


async def test_empty_token_allowed_only_when_opted_in():
    r = await _status(_BearerAuth(_ok_app, "", allow_unauthenticated=True))
    assert r.status_code == 200


async def test_non_http_scopes_pass_through():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])

    await _BearerAuth(app, "tok")({"type": "lifespan"}, None, None)
    assert seen == ["lifespan"]


def test_server_app_is_wrapped_with_configured_token():
    import server

    assert isinstance(server.app, _BearerAuth)
    assert server.app.expected == b"Bearer test-token"


async def test_mcp_transport_allows_only_configured_hosts_and_origins(monkeypatch):
    import config
    from mcp.server.fastmcp import FastMCP
    from mcp_instance import _transport_security

    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "nas.local:8787, arr-mcp.example.com, ")
    monkeypatch.setattr(config, "MCP_ALLOWED_HOSTS", config._csv("MCP_ALLOWED_HOSTS"))
    monkeypatch.setattr(config, "MCP_ALLOWED_ORIGINS", ["https://arr-mcp.example.com"])
    app = FastMCP("test", transport_security=_transport_security()).streamable_http_app()
    wrapped = _BearerAuth(app, "tok")
    headers = {
        "Authorization": "Bearer tok",
        "Accept": "application/json, text/event-stream",
    }
    initialize = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    transport = httpx.ASGITransport(app=wrapped)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=transport, base_url="http://nas.local:8787", headers=headers
    ) as client:
        for host in ("localhost:8787", "nas.local:8787", "arr-mcp.example.com"):
            response = await client.post("/mcp", json=initialize, headers={"Host": host})
            assert response.status_code == 200 and "mcp-session-id" in response.headers
        trusted = {"Origin": "https://arr-mcp.example.com"}
        assert (await client.post("/mcp", json=initialize, headers=trusted)).status_code == 200
        assert (await client.get("/mcp", headers={"Origin": "https://other.test"})).status_code == 403
        assert (await client.get("/mcp", headers={"Host": "other.test"})).status_code == 421
        assert (await client.get("/mcp", headers={"Authorization": ""})).status_code == 401
