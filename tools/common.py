"""Shared helpers and the cross-service health overview tool.

Importing this module registers `stack_health` on the shared FastMCP instance.
The `_*` helpers here are imported by the per-service tool modules.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import ceil
from typing import Literal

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
async def stack_diagnose_missing(media_type: Literal["episode", "movie"], media_id: int) -> dict:
    """Check one Sonarr episode ID or Radarr movie ID for a file, monitoring,
    queue activity and manager/indexer health. No search, grab or changes.
    Warnings are context and may be unrelated to this particular title."""
    if media_type not in ("episode", "movie") or media_id <= 0:
        raise ValueError("Supply episode or movie and a positive local ID")
    movie = media_type == "movie"
    service = "radarr" if movie else "sonarr"
    client = _require(config.ALL_SERVICES[service], service)
    try:
        record = await client.get(f"{media_type}/{media_id}")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return {"service": service, "id": media_id, "status": "not_found"}
        raise
    if record.get("id") != media_id:
        raise ValueError("Manager returned a different ID")
    result = {
        "service": service, "id": media_id, "title": record.get("title"),
        "hasFile": record.get("hasFile"), "monitored": record.get("monitored"),
    }
    future = False
    if movie:
        result.update({key: record.get(key) for key in (
            "minimumAvailability", "isAvailable", "inCinemas", "digitalRelease", "physicalRelease",
        )})
    else:
        result["airDateUtc"] = record.get("airDateUtc")
        try:
            future = datetime.fromisoformat(result["airDateUtc"]) > datetime.now(timezone.utc)
        except (ValueError, TypeError):
            pass
    if not movie and record.get("seriesId"):
        series = await client.get(f"series/{record['seriesId']}")
        result["seriesMonitored"] = series.get("monitored")
        result["seasonMonitored"] = next((
            season.get("monitored") for season in series.get("seasons") or []
            if season.get("seasonNumber") == record.get("seasonNumber")
        ), None)
    queue = await _queue_records(client, "includeMovie" if movie else "includeEpisode")
    related = [row for row in queue if row.get(media_type + "Id") == media_id]
    result["queueIds"] = [r.get("id") for r in related[:20]]
    result["queueCount"] = len(related)
    for name, app in ((service, client), ("prowlarr", config.PROWLARR)):
        if app is None:
            result[name + "Health"] = "not_configured"
            continue
        try:
            health = await app.get("health")
            if not isinstance(health, list):
                raise ValueError("Expected health list")
            result[name + "Health"] = [
                {"type": item.get("type"), "source": item.get("source")} for item in health[:10]
            ]
        except (httpx.HTTPError, ValueError):
            result[name + "Health"] = "unavailable"
    if result["hasFile"]:
        result["next"] = "The manager reports a file. Check media server indexing and library paths."
    elif related:
        result["next"] = "Inspect the matching queue entries before starting another search."
    elif future:
        result["next"] = "The episode has not aired yet according to Sonarr."
    elif movie and result.get("isAvailable") is False:
        result["next"] = "Radarr reports this movie is not yet available. Check minimum availability."
    elif any(result.get(k) is False for k in ("monitored", "seriesMonitored")):
        result["next"] = "Check monitoring settings before expecting an automatic grab."
    else:
        result["next"] = "Check release timing, health warnings and interactive search rejections."
    return result
