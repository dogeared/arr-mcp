"""Shared helpers and the cross-service health overview tool.

Importing this module registers `stack_health` on the shared FastMCP instance.
The `_*` helpers here are imported by the per-service tool modules.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from math import ceil
from time import monotonic

import httpx

from mcp.types import ToolAnnotations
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


def _brief_queue_item(x: dict, detailed: bool = False) -> dict:
    item = {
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

    if detailed:
        item.update({
            "movieId": x.get("movieId") or (x.get("movie") or {}).get("id"),
            "seriesId": x.get("seriesId") or item["seriesId"],
            "episodeId": x.get("episodeId"),
            "downloadClient": x.get("downloadClient"),
            "downloadId": x.get("downloadId"),
            "statusMessages": [
                {"title": group.get("title"), "messages": (group.get("messages") or [])[:10]}
                for group in (x.get("statusMessages") or [])[:10]
            ],
        })
    return item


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
        x.get("status") in ("failed", "warning", "downloadClientUnavailable")
        or x.get("trackedDownloadState") in ("importBlocked", "failedPending", "failed")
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
HEALTH_TIMEOUT = 5.0


async def _probe(client) -> dict:
    if client is None:
        return {"status": "not_configured"}
    start = monotonic()
    result = {"status": "DOWN"}
    try:
        async with asyncio.timeout(HEALTH_TIMEOUT):
            await client.get(client.status_path)
        result["status"] = "up"
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        result["reason"] = "authentication_failed" if code in (401, 403) else f"http_{code}"
    except (TimeoutError, httpx.TimeoutException):
        result["reason"] = "timeout"
    except httpx.RequestError:
        result["reason"] = "connection_failed"
    except Exception:
        result["reason"] = "unexpected_response"
    result["latency_ms"] = round((monotonic() - start) * 1000)
    return result


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def stack_health(detailed: bool = False) -> dict:
    """Check service reachability concurrently, with a five-second deadline per service.
    Use this first to check the stack. Includes the server version in arr_mcp_version.
    Set detailed=True for latency and failure reasons. A successful status check
    does not guarantee permission to call every endpoint."""
    services = config.ALL_SERVICES
    results = await asyncio.gather(*(_probe(c) for c in services.values()))
    return {
        "arr_mcp_version": __version__,
        **{name: result if detailed else result["status"]
           for name, result in zip(services, results)},
    }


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
