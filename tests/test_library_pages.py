import pytest

from tools.radarr import radarr_movies
from tools.sonarr import sonarr_series


@pytest.mark.parametrize("tool,url", [
    (sonarr_series, "http://sonarr.test/api/v3/series"),
    (radarr_movies, "http://radarr.test/api/v3/movie"),
])
async def test_library_window(mock_http, tool, url):
    mock_http.get(url).respond(json=[{"title": t} for t in ["Zed", "ABC", "Beta", "Echo"]])
    assert len(await tool()) == 4
    assert [r["title"] for r in await tool("e", offset=1, limit=1)] == ["Echo"]
    assert await tool(offset=4) == []
    for kwargs in ({"limit": 0}, {"limit": 1001}, {"offset": -1}):
        with pytest.raises(ValueError):
            await tool(**kwargs)
    assert len(mock_http.calls) == 3


@pytest.mark.parametrize("name", ["sonarr_series", "radarr_movies"])
async def test_mcp_rejects_invalid_limits(mock_http, name):
    from server import mcp
    from mcp.server.fastmcp.exceptions import ToolError
    with pytest.raises(ToolError, match="limit"):
        await mcp.call_tool(name, {"limit": 0})
    assert not mock_http.calls
