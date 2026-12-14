"""Shared helpers and the cross-service health overview tool.

Importing this module registers `stack_health` on the shared FastMCP instance.
The `_*` helpers here are imported by the per-service tool modules.
"""
from __future__ import annotations

from collections import Counter
from math import ceil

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


def _rejection_summary(releases: list[dict]) -> dict:
    """Count each reason at most once per release, before display truncation."""
    reasons = Counter()
    rejected = unknown = temporary = 0
    for release in releases:
        if release.get("temporarilyRejected"):
            temporary += 1
        messages = {msg.strip() for msg in release.get("rejections") or [] if msg and msg.strip()}
        if messages or release.get("rejected") is True or release.get("temporarilyRejected"):
            rejected += 1
            reasons.update(messages or {"No reason supplied"})
        elif release.get("rejected") is not False:
            unknown += 1
    ranked = sorted(reasons.items(), key=lambda pair: (-pair[1], pair[0]))
    return {
        "total": len(releases), "rejected": rejected, "unknown": unknown,
        "temporarilyRejected": temporary,
        "notRejected": len(releases) - rejected - unknown,
        "reasons": [{"reason": reason, "releases": count} for reason, count in ranked[:20]],
        "omittedReasons": max(0, len(ranked) - 20),
    }
