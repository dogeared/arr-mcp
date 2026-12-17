"""Explain Radarr upgrade targets from its own file and profile data."""
from typing import Annotated

from pydantic import Field
from mcp.types import ToolAnnotations

import config
from mcp_instance import mcp
from tools.radarr import _client


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def stack_upgrade_candidates(
    limit: Annotated[int, Field(ge=1, le=100)] = 30,
    offset: Annotated[int, Field(ge=0)] = 0,
    instance: str | None = None,
) -> dict:
    """Check a page of movies with files for unmet quality or format targets.
    Follow nextOffset even when no candidates appear. Flags unmonitored movies
    and disabled upgrades. Does not search for releases or predict availability."""
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 1–100 and a non-negative offset")
    if config.MCP_ENABLED_SERVICES and "radarr" not in config.MCP_ENABLED_SERVICES:
        raise ValueError("Radarr disabled")
    client = _client(instance)
    profiles = {p["id"]: p for p in await client.get("qualityprofile") if type(p.get("id")) is int}
    movies = [m for m in await client.get("movie") if m.get("hasFile")]
    if any(type(m.get("id")) is not int for m in movies):
        raise ValueError("Expected Radarr movie IDs")
    movies.sort(key=lambda m: m["id"])
    page = movies[offset:offset + limit]
    # The embedded movieFile often lacks the calculated custom format score.
    ids = [m["movieFileId"] for m in page if type(m.get("movieFileId")) is int and m["movieFileId"] > 0]
    files = {}
    if ids:
        details = await client.get("moviefile", params={"movieFileIds": ids})
        files = {(f.get("id"), f.get("movieId")): f for f in details}
    rows = []
    unknown = 0
    for movie in page:
        file = files.get((movie.get("movieFileId"), movie["id"])) or movie.get("movieFile") or {}
        profile = profiles.get(movie.get("qualityProfileId")) or {}
        score, target = file.get("customFormatScore"), profile.get("cutoffFormatScore")
        quality = file.get("qualityCutoffNotMet")
        below_score = score < target if type(score) is int and type(target) is int else None
        if quality is not True and below_score is not True:
            if quality is None or below_score is None:
                unknown += 1
            continue
        blockers = []
        if movie.get("monitored") is False:
            blockers.append("unmonitored")
        if profile.get("upgradeAllowed") is False:
            blockers.append("upgrades_disabled")
        rows.append({
            "id": movie["id"], "title": movie.get("title"), "profile": profile.get("name"),
            "quality": ((file.get("quality") or {}).get("quality") or {}).get("name"),
            "belowQualityCutoff": quality, "score": score, "targetScore": target,
            "belowScoreCutoff": below_score, "blockers": blockers,
        })
    end = offset + len(page)
    return {
        "checked": len(page), "indeterminate": unknown, "items": rows,
        "nextOffset": end if end < len(movies) else None,
    }
