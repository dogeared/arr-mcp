"""Shared helpers and the cross-service health overview tool.

Importing this module registers `stack_health` on the shared FastMCP instance.
The `_*` helpers here are imported by the per-service tool modules.
"""
from __future__ import annotations

from math import ceil

import httpx

from mcp_instance import mcp

import config
from version import __version__


# --- helpers ----------------------------------------------------------------
def _require(client, label: str):
    if client is None:
        raise ValueError(
            f"{label} is not configured. Set its URL and API key env vars and restart."
        )
    return client


def _records(data, key: str = "records") -> list:
    """Rows from a list endpoint, whether it returns a bare list or a paged
    envelope like {"records": [...]} (Bazarr uses {"data": [...]})."""
    if isinstance(data, dict):
        return data.get(key) or []
    return data or []


def _brief_series(s: dict) -> dict:
    st = s.get("statistics", {}) or {}
    return {
        "id": s.get("id"),
        "title": s.get("title"),
        "year": s.get("year"),
        "monitored": s.get("monitored"),
        "status": s.get("status"),
        "have": st.get("episodeFileCount"),
        "total": st.get("episodeCount"),
        "percentOfEpisodes": st.get("percentOfEpisodes"),
    }


def _brief_queue_item(x: dict) -> dict:
    return {
        "id": x.get("id"),
        "title": x.get("title"),
        "series": (x.get("series") or {}).get("title"),
        "seriesId": (x.get("series") or {}).get("id"),
        "movie": (x.get("movie") or {}).get("title"),
        "status": x.get("status"),
        "trackedDownloadState": x.get("trackedDownloadState"),
        "trackedDownloadStatus": x.get("trackedDownloadStatus"),
        "errorMessage": x.get("errorMessage"),
        "sizeleft": x.get("sizeleft"),
        "timeleft": x.get("timeleft"),
    }


async def _queue_records(client, include: str) -> list[dict]:
    """Read the whole queue, including servers that cap the requested page size."""
    params = {"pageSize": 250, include: "true"}
    data = await client.get("queue", params=params)
    records = _records(data)
    if not records or not isinstance(data, dict):
        return records

    total = data.get("totalRecords") or len(records)
    page_size = data.get("pageSize") or len(records)
    for page in range(2, ceil(total / page_size) + 1):
        data = await client.get("queue", params={**params, "page": page})
        batch = _records(data)
        if not batch:
            break
        records.extend(batch)
    return records


def _is_stuck(x: dict) -> bool:
    return (
        x.get("status") in ("failed", "warning")
        or x.get("trackedDownloadStatus") in ("warning", "error")
    )


def _brief_release(r: dict) -> dict:
    q = ((r.get("quality") or {}).get("quality")) or {}
    return {
        "title": r.get("title"),
        "quality": q.get("name"),
        "resolution": q.get("resolution"),
        "sizeGB": round((r.get("size") or 0) / (1024 ** 3), 2),
        "protocol": r.get("protocol"),
        "seeders": r.get("seeders"),
        "indexer": r.get("indexer"),
        "cfScore": r.get("customFormatScore"),
        "rejected": bool(r.get("rejected")),
        "rejections": (r.get("rejections") or [])[:3],
        "guid": r.get("guid"),
        "indexerId": r.get("indexerId"),
    }


# ============================================================================
# HEALTH / OVERVIEW
# ============================================================================
@mcp.tool()
async def stack_health() -> dict:
    """Ping every configured service and report which are up. Cheap and safe;
    use this first to confirm the stack is reachable before other calls.
    Also reports this server's own version under `arr_mcp_version`."""
    out: dict = {"arr_mcp_version": __version__}
    for name, client in config.ALL_SERVICES.items():
        if client is None:
            out[name] = "not_configured"
        else:
            out[name] = "up" if await client.ping() else "DOWN"
    return out


@mcp.tool()
async def stack_trace_request(request_id: int) -> dict:
    """Trace one Seerr request through the configured Radarr or Sonarr and Jellyfin.
    Read-only. Matches by external ID. A series match does not prove all requested
    episodes are present. The configured library may differ from Seerr's target."""
    if request_id <= 0:
        raise ValueError("Supply a positive request ID")
    requests = _require(config.JELLYSEERR, "Jellyseerr")
    request = await requests.get(f"request/{request_id}")
    media = request.get("media") or {}
    kind = request.get("type") or media.get("mediaType")
    if kind not in ("movie", "tv"):
        raise ValueError("Unknown request media type")
    movie = kind == "movie"
    provider = "tmdb" if movie else "tvdb"
    key = provider + "Id"
    external_id = media.get(key)
    result = {
        "requestId": request_id, "requestStatus": request.get("status"),
        "mediaStatus": media.get("status4k" if request.get("is4k") else "status"),
        "type": kind, "is4k": bool(request.get("is4k")), key: external_id,
        "manager": "radarr" if movie else "sonarr",
    }
    if type(external_id) is not int or external_id <= 0:
        return {**result, "library": "missing_external_id", "jellyfin": "unknown"}
    manager = config.RADARR if movie else config.SONARR
    if manager is None:
        result["library"] = "not_configured"
    else:
        try:
            library = await manager.get("movie" if movie else "series", params={key: external_id})
            matches = [row for row in library if row.get(key) == external_id]
            result["library"] = [
                {"id": row["id"], "title": row.get("title"), "monitored": row.get("monitored"),
                 **({"hasFile": row.get("hasFile")} if movie else
                    {"episodeFiles": (row.get("statistics") or {}).get("episodeFileCount")})}
                for row in matches
            ]
        except (httpx.HTTPError, ValueError):
            result["library"] = "unavailable"
        else:
            if matches:
                try:
                    queue = await _queue_records(manager, "includeMovie" if movie else "includeSeries")
                    id_key = "movieId" if movie else "seriesId"
                    ids = {row["id"] for row in matches}
                    relevant = [row for row in queue if row.get(id_key) in ids]
                    result["queueCount"] = len(relevant)
                    result["queue"] = [_brief_queue_item(row) for row in relevant[:20]]
                except (httpx.HTTPError, ValueError):
                    result["queue"] = "unavailable"
    if config.JELLYFIN is None:
        result["jellyfin"] = "not_configured"
    else:
        try:
            result["jellyfin"] = await _find_in_jellyfin(config.JELLYFIN, provider, external_id, movie)
        except (httpx.HTTPError, ValueError):
            result["jellyfin"] = "unavailable"
    return result


async def _find_in_jellyfin(client, provider, external_id, movie):
    """Find the first exact provider match. Never report a capped scan as absent."""
    start = 0
    for _ in range(40):
        data = await client.get("Items", params={
            "Recursive": "true", "IncludeItemTypes": "Movie" if movie else "Series",
            "Fields": "ProviderIds", "Limit": 500, "StartIndex": start,
            "EnableImages": "false", "EnableTotalRecordCount": "true",
        })
        batch = data.get("Items") or []
        for item in batch:
            ids = item.get("ProviderIds") or {}
            if any(k.lower() == provider and str(v) == str(external_id) for k, v in ids.items()):
                return [{"id": item.get("Id"), "name": item.get("Name")}]
        start += len(batch)
        total = data.get("TotalRecordCount")
        if total is not None and start >= total:
            return []
        if not batch:
            return [] if total is None else "incomplete"
    return "incomplete"
