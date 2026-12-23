"""Compare Radarr files with movie IDs visible to one media server token."""
import asyncio
from typing import Literal

from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.common import _require
from tools.radarr import _client


async def _movie_ids(server):
    plex = server == "plex"
    if plex:
        client = _require(config._client("PLEX_URL", "PLEX_TOKEN", "", key_header="X-Plex-Token", name="Plex"),
                          "Plex (PLEX_URL and PLEX_TOKEN)")
        data = await client.get("library/sections", accept="application/json")
        sections = [str(s["key"]) for s in data["MediaContainer"]["Directory"] if s.get("type") == "movie"]
        if not sections or not all(key.isdecimal() for key in sections):
            raise ValueError("No readable Plex movie sections")
    else:
        client = _require(config.JELLYFIN, "Jellyfin")
        sections = [None]

    ids = set()
    unidentified = pages = 0
    for section in sections:
        start = 0
        seen = set()
        total = None
        while True:
            pages += 1
            if pages > 40:
                raise ValueError("Movie scan exceeded 40 pages")
            if plex:
                data = await client.get(f"library/sections/{section}/all", params={
                    "includeGuids": 1, "X-Plex-Container-Start": start, "X-Plex-Container-Size": 500,
                }, accept="application/json")
                container = data["MediaContainer"]
                rows = container.get("Metadata", [])
                count = container.get("totalSize")
                if container.get("offset", start) != start:
                    raise ValueError("Unexpected Plex offset")
            else:
                data = await client.get("Items", params={
                    "Recursive": "true", "IncludeItemTypes": "Movie", "Fields": "ProviderIds",
                    "Limit": 500, "StartIndex": start, "EnableTotalRecordCount": "true",
                    "EnableImages": "false", "IsVirtualItem": "false",
                })
                rows, count = data["Items"], data["TotalRecordCount"]
            if type(count) is not int or (total is not None and total != count):
                raise ValueError("Missing or changing movie count")
            total = count
            for row in rows:
                key = row.get("ratingKey" if plex else "Id")
                if not key or key in seen:
                    raise ValueError("Missing or repeated movie ID")
                seen.add(key)
                if plex:
                    tmdb = next((g["id"][7:] for g in row.get("Guid") or []
                                 if g.get("id", "").startswith("tmdb://")), None)
                    legacy = row.get("guid") or ""
                    if not tmdb and legacy.startswith("com.plexapp.agents.themoviedb://"):
                        tmdb = legacy.split("://", 1)[1].split("?", 1)[0]
                else:
                    providers = row.get("ProviderIds") or {}
                    tmdb = next((v for k, v in providers.items() if k.lower() == "tmdb"), None)
                if str(tmdb).isdecimal() and int(tmdb) > 0:
                    ids.add(int(tmdb))
                else:
                    unidentified += 1
            start += len(rows)
            if start == total:
                break
            if not rows or start > total:
                raise ValueError("Incomplete movie scan")
    return ids, unidentified


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def stack_library_audit(
    server: Literal["plex", "jellyfin"], limit: int = 30, offset: int = 0, instance: str | None = None,
) -> dict:
    """Find Radarr movies with files lacking a TMDB match on one visible server.
    Each call scans both libraries. Unmatched does not prove absence. Check access,
    provider metadata and editions. High serverWithoutTmdb makes matches unreliable.
    At most 40 server pages and 60 seconds."""
    if server not in ("plex", "jellyfin") or not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Choose plex or jellyfin, limit 1–100 and a non-negative offset")
    if config.MCP_ENABLED_SERVICES and not {"radarr", server} <= config.MCP_ENABLED_SERVICES:
        raise ValueError("Service disabled")
    if "radarr_movies" in config.MCP_DISABLED_TOOLS:
        raise ValueError("Radarr library disabled")
    client = _client(instance)
    try:
        async with asyncio.timeout(60):
            ids, unidentified = await _movie_ids(server)
            movies = await client.get("movie")
    except (KeyError, TypeError, AttributeError, TimeoutError) as exc:
        raise ValueError("Incomplete library scan") from exc
    unmatched = []
    unknown = matched = 0
    for movie in movies:
        if not movie.get("hasFile"):
            continue
        tmdb = movie.get("tmdbId")
        if type(tmdb) is not int or tmdb <= 0:
            unknown += 1
        elif tmdb in ids:
            matched += 1
        else:
            unmatched.append({key: movie.get(key) for key in ("id", "title", "year", "tmdbId")})
    unmatched.sort(key=lambda row: row["id"])
    return {
        "server": server, "matched": matched, "unmatched": len(unmatched),
        "serverWithoutTmdb": unidentified, "radarrWithoutTmdb": unknown,
        "items": unmatched[offset:offset + limit],
    }
