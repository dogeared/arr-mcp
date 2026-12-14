"""Tautulli activity without user or session details."""
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _require


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def tautulli_activity() -> dict:
    """Current Plex streams, bandwidth (kbps) and transcode counts via Tautulli 2.18+."""
    client = config._client("TAUTULLI_URL", "TAUTULLI_API_KEY", "api/v2", name="Tautulli")
    result = await _require(client, "Tautulli").get("", params={"cmd": "get_activity"})
    response = result.get("response") or {}
    if response.get("result") != "success":
        raise ValueError("Tautulli activity unavailable. Check Plex connectivity and API permissions.")
    data = response.get("data")
    if not data:
        return {"status": "unavailable", "reason": "Check the Plex connection in Tautulli."}
    return {k: data.get(k) for k in (
        "stream_count", "stream_count_direct_play", "stream_count_direct_stream",
        "stream_count_transcode", "total_bandwidth", "lan_bandwidth", "wan_bandwidth",
    )}
