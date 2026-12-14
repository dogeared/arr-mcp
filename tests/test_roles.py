import json

import httpx
import pytest
from mcp.server.fastmcp import FastMCP

from server import _BearerAuth, _RoleRouter


@pytest.mark.parametrize("tokens", [("", "read", ""), ("same", "same", ""), ("admin", "x", "x")])
def test_roles_reject_ambiguous_config(tokens):
    with pytest.raises(ValueError):
        _RoleRouter(None, *tokens)


async def test_http_roles_do_not_share_sessions():
    from contextlib import AsyncExitStack
    admin = FastMCP("admin").streamable_http_app()
    router = _RoleRouter(_BearerAuth(admin, "admin"), "admin", "reader", "operator")
    headers = {"Accept": "application/json, text/event-stream"}
    async with AsyncExitStack() as stack:
        for app in [admin, *(app for _, app in router.roles)]:
            await stack.enter_async_context(app.router.lifespan_context(app))
        c = await stack.enter_async_context(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=router), base_url="http://localhost:8787", headers=headers,
        ))

        async def call(method, params, number=1):
            return await c.post("/mcp", json={
                "jsonrpc": "2.0", "method": method, "params": params, "id": number,
            })

        def result(response):
            return next(json.loads(line[6:]) for line in response.text.splitlines()
                        if line.startswith("data: ") and line[6:].strip())["result"]

        for role in ("reader", "operator"):
            c.headers["authorization"] = "Bearer " + role
            c.headers.pop("mcp-session-id", None)
            response = await call("initialize", {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            })
            c.headers["mcp-session-id"] = response.headers["mcp-session-id"]
            await c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
            names = {t["name"] for t in result(await call("tools/list", {}, 2))["tools"]}
            assert "sonarr_series" in names and "sonarr_delete_series" not in names
            assert ("radarr_add_movie" in names) == (role == "operator")
            assert result(await call("tools/call", {"name": "sonarr_delete_series", "arguments": {}}, 3))["isError"]
            c.headers["authorization"] = "Bearer admin"
            assert (await call("tools/list", {}, 4)).status_code == 404
        c.headers["authorization"] = "Bearer wrong"
        assert (await call("tools/list", {})).status_code == 401


async def test_role_catalog_policy():
    from server import mcp
    from tools.roles import role_tools
    catalog = {tool.name: tool for tool in await mcp.list_tools()}
    assert role_tools("operator") <= catalog.keys()
    assert role_tools("operator") - role_tools("viewer") == {
        "sonarr_add_series", "radarr_add_movie", "sonarr_search_season",
        "sonarr_search_episodes", "radarr_search_movies",
    }
    for name in role_tools("viewer"):
        assert "confirm" not in catalog[name].inputSchema["properties"]
        assert "WRITE ACTION" not in catalog[name].description


async def test_router_drives_all_lifespans():
    import asyncio
    router = _RoleRouter(_BearerAuth(FastMCP("admin").streamable_http_app(), "a"), "a", "v", "o")
    incoming = asyncio.Queue()
    outgoing = asyncio.Queue()
    async with asyncio.timeout(5):
        task = asyncio.create_task(router({"type": "lifespan", "state": {}}, incoming.get, outgoing.put))
        for phase in ("startup", "shutdown"):
            await incoming.put({"type": "lifespan." + phase})
            assert (await outgoing.get())["type"] == f"lifespan.{phase}.complete"
        await task


async def test_every_read_tool_has_a_viewer_decision():
    """Each read-only tool is either granted to viewers or explicitly withheld."""
    from server import mcp
    from tools.roles import _ADMIN_ONLY_READS, _READ_TOOLS
    reads = {t.name for t in await mcp.list_tools() if t.annotations.readOnlyHint}
    assert reads - _READ_TOOLS - _ADMIN_ONLY_READS == set()
    assert _READ_TOOLS & _ADMIN_ONLY_READS == set()
    assert (_READ_TOOLS | _ADMIN_ONLY_READS) - reads == set()
