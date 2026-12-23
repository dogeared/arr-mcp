import pytest

from tools import jellyseerr, prowlarr, radarr, sonarr


@pytest.mark.parametrize("tool,args,key", [
    (sonarr.sonarr_history, (), "limit"),
    (radarr.radarr_history, (), "limit"),
    (sonarr.sonarr_interactive_search, (1,), "limit"),
    (radarr.radarr_interactive_search, (1,), "limit"),
    (prowlarr.prowlarr_search, ("film",), "limit"),
    (jellyseerr.jellyseerr_media_search, ("film",), "limit"),
    (jellyseerr.jellyseerr_issues, (), "limit"),
    (jellyseerr.jellyseerr_requests, (), "take"),
])
@pytest.mark.parametrize("size", [-1, 0, 1001])
async def test_invalid_limit_before_http(mock_http, tool, args, key, size):
    with pytest.raises(ValueError, match=key):
        await tool(*args, **{key: size})
    assert not mock_http.calls


@pytest.mark.parametrize("name,key", [("radarr_history", "limit"), ("jellyseerr_requests", "take")])
async def test_mcp_limit_schema(mock_http, name, key):
    from mcp.server.fastmcp.exceptions import ToolError
    from server import mcp
    tool = next(t for t in await mcp.list_tools() if t.name == name)
    bounds = tool.inputSchema["properties"][key]
    assert (bounds["minimum"], bounds["maximum"]) == (1, 1000)
    with pytest.raises(ToolError, match=key):
        await mcp.call_tool(name, {key: 0})
    assert not mock_http.calls
