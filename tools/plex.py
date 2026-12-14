"""Plex Media Server playback summaries."""
import config
from tools.common import _require
from mcp.types import ToolAnnotations

from mcp_instance import mcp


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def plex_sessions(limit: int = 20) -> dict:
    """List currently playing Plex titles, player states and transcode decisions.
    Does not return viewer names, device IDs, file paths or network addresses."""
    client = _require(config._client(
        "PLEX_URL", "PLEX_TOKEN", "", key_header="X-Plex-Token", name="Plex",
    ), "Plex (PLEX_URL and PLEX_TOKEN)")
    if not 1 <= limit <= 100:
        raise ValueError("Use limit 1–100")
    data = await client.get("status/sessions", accept="application/json")
    container = data.get("MediaContainer")
    if not isinstance(container, dict):
        raise ValueError("Expected Plex MediaContainer. Check PLEX_URL.")
    sessions = container.get("Metadata") or []
    items = []
    for row in sessions[:limit]:
        transcode = row.get("TranscodeSession") or {}
        items.append({
            "title": row.get("title"), "series": row.get("grandparentTitle"), "type": row.get("type"),
            "state": (row.get("Player") or {}).get("state"),
            "videoDecision": transcode.get("videoDecision"),
            "audioDecision": transcode.get("audioDecision"),
        })
    return {"count": len(sessions), "items": items}
