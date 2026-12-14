import asyncio
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def test_local_stdio_without_http_token():
    script = Path(__file__).parents[1] / "server.py"
    options = StdioServerParameters(
        command=sys.executable, args=[str(script), "--stdio"],
        env={**os.environ, "MCP_AUTH_TOKEN": "", **{name + "_API_KEY": "" for name in ("SONARR", "RADARR", "PROWLARR", "BAZARR", "JELLYSEERR", "JELLYFIN", "SEERR")}},
    )
    async with asyncio.timeout(15):
        async with stdio_client(options) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                assert (await session.initialize()).serverInfo.name == "arr-mcp"
                assert "sonarr_series" in {t.name for t in (await session.list_tools()).tools}
                health = await session.call_tool("stack_health", {})
                assert not health.isError and "not_configured" in health.content[0].text
                result = await session.call_tool("sonarr_series", {})
                assert result.isError and "not configured" in result.content[0].text
