"""Read-only Lidarr music library tools."""
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _require


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def lidarr_artists(query: str = "", limit: int = 30, offset: int = 0) -> list[dict]:
    """Browse tracked artists with track file counts. Filter by artist name before paging. A short page marks the end."""
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 1–100 and a non-negative offset")
    artists = await _require(config.LIDARR, "Lidarr").get("artist")
    matches = [a for a in artists if a.get("id") and a.get("artistName") and query.casefold() in a["artistName"].casefold()]
    matches.sort(key=lambda a: (a["artistName"].casefold(), a["id"]))
    return [
        {"id": a["id"], "artist": a["artistName"], "monitored": a.get("monitored"),
         "files": (a.get("statistics") or {}).get("trackFileCount")}
        for a in matches[offset:offset + limit]
    ]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def lidarr_albums(artist_id: int, limit: int = 30, offset: int = 0) -> list[dict]:
    """List an artist's tracked albums, release dates and track counts by Lidarr artist ID. A short page marks the end."""
    if artist_id <= 0 or not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Supply a positive artist ID, limit 1–100 and a non-negative offset")
    albums = await _require(config.LIDARR, "Lidarr").get("album", params={"artistId": artist_id})
    rows = [a for a in albums if a.get("id") and a.get("artistId") == artist_id]
    rows.sort(key=lambda a: (a.get("releaseDate") or "9999", a["id"]))
    return [
        {"id": a["id"], "title": a.get("title"), "monitored": a.get("monitored"),
         "releaseDate": a.get("releaseDate"), "tracks": (a.get("statistics") or {}).get("trackCount"),
         "files": (a.get("statistics") or {}).get("trackFileCount")}
        for a in rows[offset:offset + limit]
    ]
