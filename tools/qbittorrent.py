"""Read-only qBittorrent Web API v2 integration."""
import os
from typing import Literal

import httpx
from mcp.types import ToolAnnotations

from mcp_instance import mcp


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def qbittorrent_queue(
    state: Literal["all", "downloading", "stalled_downloading", "errored", "completed"] = "all",
    limit: int = 30, offset: int = 0,
) -> dict:
    """List torrents by state without tracker URLs, paths or magnet links.
    Match hash to Sonarr or Radarr downloadId. Speeds are bytes per second."""
    return await _torrents(state, limit, offset)


async def _torrents(state, limit, offset, *, torrent_hash=None):
    base = os.getenv("QBITTORRENT_URL", "").strip().rstrip("/")
    user = os.getenv("QBITTORRENT_USERNAME", "")
    password = os.getenv("QBITTORRENT_PASSWORD", "")
    if not (base and user and password):
        raise ValueError("Configure QBITTORRENT_URL, QBITTORRENT_USERNAME and QBITTORRENT_PASSWORD")
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 1–100 and a non-negative offset")
    async with httpx.AsyncClient(timeout=15, base_url=base + "/api/v2/", headers={"Referer": base + "/"}) as c:
        login = await c.post("auth/login", data={"username": user, "password": password})
        login.raise_for_status()
        if login.status_code != 204 and login.text.strip() != "Ok.":
            raise ValueError("qBittorrent login failed. Check Web UI credentials.")
        try:
            params = {"filter": state, "limit": limit + 1, "offset": offset}
            if torrent_hash:
                params["hashes"] = torrent_hash.lower()
            result = await c.get("torrents/info", params=params)
            result.raise_for_status()
            rows = result.json()
        finally:
            try:
                await c.post("auth/logout")
            except httpx.HTTPError:
                pass  # The short-lived client still discards its session cookie.
    fields = ("hash", "name", "state", "category", "progress", "dlspeed", "eta", "num_seeds")
    return {"hasMore": len(rows) > limit, "items": [{field: row.get(field) for field in fields} for row in rows[:limit]]}
