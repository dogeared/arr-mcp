"""Jellyseerr (Requests) tools."""
from __future__ import annotations

from typing import Annotated, Any, Literal, Optional

from pydantic import Field
from mcp.types import ToolAnnotations
from mcp_instance import mcp

import config
from tools.common import _records, _require


# ============================================================================
# JELLYSEERR (Requests) — existing tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyseerr_requests(filter: str = "all", take: Annotated[int, Field(ge=1, le=1000)] = 30, requested_by: Optional[int] = None) -> Any:
    """Recent media requests. requested_by filters by Seerr user ID. `filter` is one of Jellyseerr's filters
    (all, pending, approved, available, processing, unavailable, failed)."""
    if not 1 <= take <= 1000:
        raise ValueError("Use take from 1 to 1000")
    params = {"take": take, "filter": filter, "sort": "added"}
    if requested_by is not None:
        if requested_by <= 0:
            raise ValueError("requested_by must be a positive Seerr user ID")
        params["requestedBy"] = requested_by
    return await _require(config.JELLYSEERR, "Jellyseerr").get("request", params=params)


# ============================================================================
# JELLYSEERR (Requests) — new management tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyseerr_request_detail(request_id: int) -> Any:
    """Full detail for one media request (READ-ONLY)."""
    return await _require(config.JELLYSEERR, "Jellyseerr").get(f"request/{request_id}")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def jellyseerr_update_request(
    request_id: int, action: str, confirm: bool = False
) -> dict:
    """Approve or decline a media request.

    GUARDED WRITE. `action` is one of 'approve' or 'decline'. With confirm=False
    (default) changes NOTHING — returns a preview. Re-call with confirm=True to
    POST request/{id}/{action}.
    """
    client = _require(config.JELLYSEERR, "Jellyseerr")
    action = (action or "").lower()
    if action not in ("approve", "decline"):
        return {
            "action": "error",
            "reason": "action must be 'approve' or 'decline'.",
        }
    preview = {"requestId": request_id, "requestedAction": action}
    if not confirm:
        preview["action"] = "preview"
        preview["note"] = f"Nothing changed. Re-call with confirm=True to {action} this request."
        return preview
    r = await client.post(f"request/{request_id}/{action}")
    return {"action": action, "requestId": request_id, "result": r}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyseerr_media_search(query: str, limit: Annotated[int, Field(ge=1, le=1000)] = 20) -> dict:
    """Search Jellyseerr for media (READ-ONLY).

    Returns brief rows: title, mediaType, tmdbId, year, status.
    """
    if not 1 <= limit <= 1000:
        raise ValueError("Use limit from 1 to 1000")
    client = _require(config.JELLYSEERR, "Jellyseerr")
    data = await client.get("search", params={"query": query})
    results = _records(data, "results")
    out = []
    for r in results[:limit]:
        date = r.get("releaseDate") or r.get("firstAirDate") or ""
        out.append(
            {
                "title": r.get("title") or r.get("name"),
                "mediaType": r.get("mediaType"),
                "tmdbId": r.get("id"),
                "year": date[:4] if date else None,
                "status": (r.get("mediaInfo") or {}).get("status"),
            }
        )
    return {"count": len(out), "results": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyseerr_issues(limit: Annotated[int, Field(ge=1, le=1000)] = 20) -> Any:
    """List reported issues in Jellyseerr (READ-ONLY)."""
    if not 1 <= limit <= 1000:
        raise ValueError("Use limit from 1 to 1000")
    return await _require(config.JELLYSEERR, "Jellyseerr").get(
        "issue", params={"take": limit, "sort": "added"}
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def jellyseerr_delete_request(request_id: int, confirm: bool = False) -> dict:
    """Delete a media request from Jellyseerr.

    GUARDED WRITE. With confirm=False (default) deletes NOTHING — returns a preview.
    Re-call with confirm=True to DELETE request/{id}.
    """
    client = _require(config.JELLYSEERR, "Jellyseerr")
    preview = {"requestId": request_id}
    if not confirm:
        preview["action"] = "preview"
        preview["note"] = "Nothing deleted. Re-call with confirm=True to delete this request."
        return preview
    status = await client.delete(f"request/{request_id}")
    return {**preview, "action": "deleted", "deleteHttpStatus": status}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def jellyseerr_create_request(
    media_type: Literal["movie", "tv"], tmdb_id: int,
    seasons: Optional[list[int]] = None, is_4k: bool = False, confirm: bool = False,
) -> dict:
    """Request a movie or specific TV seasons by TMDB ID. Preview first.
    Confirming may immediately trigger downloads under the Seerr API user's permissions."""
    client = _require(config.JELLYSEERR, "Jellyseerr")
    if media_type not in ("movie", "tv") or tmdb_id <= 0:
        raise ValueError("Supply movie or tv and a positive TMDB ID")
    payload = {"mediaType": media_type, "mediaId": tmdb_id, "is4k": is_4k}
    if media_type == "tv":
        if not seasons or any(n < 0 for n in seasons):
            raise ValueError("TV requests require explicit non-negative season numbers")
        payload["seasons"] = sorted(set(seasons))
    elif seasons is not None:
        raise ValueError("Omit seasons for movies")
    if not confirm:
        return {"action": "preview", "request": payload}
    result = await client.post("request", json=payload)
    if not result.get("id"):
        return {"action": "none", "reason": "No request ID returned. Check availability before retrying."}
    return {"action": "requested", "requestId": result["id"], "status": result.get("status")}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def jellyseerr_retry_request(request_id: int, confirm: bool = False) -> dict:
    """Retry a failed Seerr request. Preview first. Requires Manage Requests permission."""
    client = _require(config.JELLYSEERR, "Jellyseerr")
    if request_id <= 0:
        raise ValueError("Supply a positive request ID")
    if not confirm:
        return {"action": "preview", "requestId": request_id}
    result = await client.post(f"request/{request_id}/retry")
    return {"action": "retried", "requestId": request_id, "status": result.get("status")}
