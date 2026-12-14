import os
import subprocess
import sys


def test_catalog_filters():
    subprocess.run([sys.executable, "-c", """
import asyncio
import config
from server import mcp
from mcp.server.fastmcp.exceptions import ToolError

async def check():
    tools = {t.name for t in await mcp.list_tools()}
    assert "sonarr_series" in tools and "stack_health" in tools
    assert {n.split("_")[0] for n in tools} == {"sonarr", "stack"}
    assert config.BAZARR is None and config.ALL_SERVICES["bazarr"] is None
    assert "sonarr_delete_series" not in tools
    try:
        await mcp.call_tool("sonarr_delete_series", {})
    except ToolError as exc:
        assert "Unknown tool" in str(exc)
    else:
        raise AssertionError("disabled tool still callable")

asyncio.run(check())
"""], check=True, env={**os.environ, "MCP_ENABLED_SERVICES": "sonarr, radarr",
                      "MCP_CONFIGURED_ONLY": "true", "RADARR_API_KEY": "",
                      "MCP_DISABLED_TOOLS": "sonarr_delete_series"})


def test_unknown_disabled_name_fails_startup():
    result = subprocess.run([sys.executable, "-c", "import server"], capture_output=True,
                            env={**os.environ, "MCP_DISABLED_TOOLS": "sonarr_delete_seires"})
    assert result.returncode and b"Unknown tool in MCP_DISABLED_TOOLS" in result.stderr


async def test_direct_registration_and_bazarr_dependency(monkeypatch):
    import config
    from mcp_instance import SelectedMCP
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"bazarr"})
    app = SelectedMCP("test")
    for name in ("sonarr_example", "bazarr_download_episode_subtitle", "bazarr_sync_episode_subtitle",
                 "bazarr_movie_subtitle_search"):
        app.add_tool(lambda: None, name=name)
    assert [t.name for t in await app.list_tools()] == ["bazarr_movie_subtitle_search"]


def test_read_only_and_catalog_filters_combine():
    """Both policies must allow a tool, and write tools hidden by read-only
    mode still count as known names for MCP_DISABLED_TOOLS validation."""
    subprocess.run([sys.executable, "-c", """
import asyncio
from server import mcp

async def check():
    tools = {t.name for t in await mcp.list_tools()}
    assert "sonarr_queue" in tools
    assert "sonarr_series" not in tools
    assert "sonarr_delete_series" not in tools
    assert not any(n.startswith("radarr_") for n in tools)

asyncio.run(check())
"""], check=True, env={**os.environ, "MCP_READ_ONLY": "true",
                      "MCP_ENABLED_SERVICES": "sonarr",
                      "MCP_DISABLED_TOOLS": "sonarr_series,sonarr_delete_series"})
