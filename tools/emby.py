"""Read-only Emby session information."""
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _require


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def emby_sessions(limit: int = 20) -> dict:
    """Summarize active Emby playback and transcode reasons. Excludes idle clients,
    user names, device identifiers, network addresses and file paths."""
    if not 1 <= limit <= 100:
        raise ValueError("Use limit 1–100")
    client = config._client("EMBY_URL", "EMBY_API_KEY", "emby", key_header="X-Emby-Token", name="Emby")
    client = _require(client, "Emby")
    if client.base.lower().endswith("/emby"):
        client.api_prefix = ""
    sessions = await client.get("Sessions")
    active = [session for session in sessions if session.get("NowPlayingItem")]
    items = []
    for session in active[:limit]:
        media = session["NowPlayingItem"]
        play = session.get("PlayState") or {}
        transcode = session.get("TranscodingInfo") or {}
        items.append({
            "title": media.get("Name"), "series": media.get("SeriesName"), "type": media.get("Type"),
            "paused": play.get("IsPaused"), "playMethod": play.get("PlayMethod"),
            "reasons": transcode.get("TranscodeReasons") or [],
        })
    return {"count": len(active), "items": items}
