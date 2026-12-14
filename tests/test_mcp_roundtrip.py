"""Exercise actual Streamable HTTP discovery and invocation without a network."""
import json

import httpx

from server import app, mcp


async def test_authenticated_mcp_roundtrip(mock_http):
    # A real client sends initialization, a notification and two session requests.
    headers = {"Accept": "application/json, text/event-stream"}
    # The session manager may be started only once for this server instance.
    async with mcp.session_manager.run(), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost:8787", headers=headers,
    ) as client:
        async def call(method, params, request_id):
            message = {"jsonrpc": "2.0", "method": method, "params": params}
            if request_id is not None:
                message["id"] = request_id
            response = await client.post("/mcp", json=message)
            if request_id is None:
                assert response.status_code == 202
                return
            assert response.status_code == 200
            if "mcp-session-id" in response.headers:
                client.headers["mcp-session-id"] = response.headers["mcp-session-id"]
            events = [json.loads(line[6:]) for line in response.text.splitlines()
                      if line.startswith("data: ") and line[6:].strip()]
            matches = [event for event in events if event.get("id") == request_id]
            assert len(matches) == 1, events
            return matches[0]["result"]

        assert (await client.post("/mcp", json={})).status_code == 401
        client.headers["Authorization"] = "Bearer test-token"
        result = await call("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        }, 1)
        client.headers["mcp-protocol-version"] = result["protocolVersion"]
        await call("notifications/initialized", {}, None)
        tools = {t["name"]: t for t in (await call("tools/list", {}, 2))["tools"]}
        assert "query" in tools["sonarr_series"]["inputSchema"]["properties"]
        mock_http.get("http://sonarr.test/api/v3/series").respond(json=[{"id": 7, "title": "Example"}])
        result = await call("tools/call", {"name": "sonarr_series", "arguments": {"query": "exam"}}, 3)
        assert not result.get("isError") and "Example" in str(result["content"])
        result = await call("tools/call", {"name": "sonarr_delete_series", "arguments": {}}, 4)
        assert result["isError"] and len(mock_http.calls) == 1
