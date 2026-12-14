import os
import subprocess
import sys

import pytest

import config


def test_invalid_setting_fails_closed(monkeypatch):
    monkeypatch.setenv("MCP_READ_ONLY", "treu")
    with pytest.raises(ValueError):
        config._read_only()


def test_read_only_registry_at_startup():
    subprocess.run([sys.executable, "-c", """
import asyncio
import server
from mcp_instance import _READ_TOOLS
from mcp.server.fastmcp.exceptions import ToolError

@server.mcp.tool()
def unknown():
    return "unexpected"

async def check():
    names = {tool.name for tool in await server.mcp.list_tools()}
    assert names == _READ_TOOLS and "sonarr_series" in names
    for name in ("unknown", "prowlarr_test_indexers", "radarr_custom_formats", "sonarr_search_season", "sonarr_delete_series"):
        try:
            await server.mcp.call_tool(name, {})
        except ToolError as err:
            assert "Unknown tool" in str(err)
        else:
            raise AssertionError(name)

asyncio.run(check())
"""], env={**os.environ, "MCP_READ_ONLY": "true", "MCP_DISABLED_TOOLS": "", "MCP_ENABLED_SERVICES": ""}, check=True)


async def test_every_read_tool_is_reviewed_for_read_only_mode():
    """A tool annotated read-only must be on the read-only list, so new read
    tools can't silently disappear when MCP_READ_ONLY=true."""
    from server import mcp
    from mcp_instance import _READ_TOOLS
    reads = {t.name for t in await mcp.list_tools() if t.annotations.readOnlyHint}
    assert reads - _READ_TOOLS == set()
    assert _READ_TOOLS - reads == set()
