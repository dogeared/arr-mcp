"""Radarr (Movies) tools."""
from __future__ import annotations

from typing import Annotated, Any, Optional

from pydantic import Field

from mcp.types import ToolAnnotations
from mcp_instance import mcp

import config
from tools.common import _rejection_summary
from tools.common import _instance, _queue_records, _records, _brief_queue_item, _brief_release, _is_stuck


def _client(instance: Optional[str], *, write=False, confirm=False, preview_instance=None):
    if write and config.RADARR_INSTANCES and confirm and preview_instance != instance:
        raise ValueError("Confirm with the same instance and preview_instance from the preview")
    return _instance("Radarr", config.RADARR, config.RADARR_INSTANCES, instance, write=write)


# ============================================================================
# RADARR (Movies) — existing tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_health(instance: Optional[str] = None) -> list[dict]:
    """Radarr health-check warnings/errors. Empty list means healthy."""
    return await _client(instance).get("health")


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_movies(
    query: Optional[str] = None, missing_only: bool = False,
    offset: Annotated[int, Field(ge=0)] = 0,
    limit: Annotated[Optional[int], Field(ge=1, le=1000)] = None,
    instance: Optional[str] = None,
) -> list[dict]:
    """List tracked movies (brief). `query` filters by title substring;
    `missing_only=True` returns only monitored movies without a file.
    Use offset and limit after filtering and sorting. Omit limit to return all matches.
    Each call reads the full library. A short page means you reached the end."""
    if offset < 0 or (limit is not None and not 1 <= limit <= 1000):
        raise ValueError("Use a non-negative offset and a limit from 1 to 1000")
    data = await _client(instance).get("movie")
    out = []
    for m in data:
        if missing_only and (m.get("hasFile") or not m.get("monitored")):
            continue
        out.append(
            {
                "id": m.get("id"),
                "title": m.get("title"),
                "year": m.get("year"),
                "monitored": m.get("monitored"),
                "hasFile": m.get("hasFile"),
            }
        )
    if query:
        q = query.lower()
        out = [m for m in out if q in (m["title"] or "").lower()]
    ordered = sorted(out, key=lambda m: (m["title"] or "").lower())
    return ordered[offset:offset + limit if limit is not None else None]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def radarr_search_movies(movie_ids: list[int], instance: Optional[str] = None) -> dict:
    """Trigger an indexer search for specific movies by id. WRITE ACTION."""
    r = await _client(instance, write=True).post(
        "command", json={"name": "MoviesSearch", "movieIds": movie_ids}
    )
    return {"commandId": r.get("id"), "status": r.get("status")}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_queue(only_stuck: bool = False, detailed: bool = False, instance: Optional[str] = None) -> dict:
    """Current Radarr download queue. only_stuck filters to warnings, failures,
    blocked imports and unavailable clients. Set detailed=True for media and client
    IDs and up to ten groups of ten status messages, which may include local paths."""
    client = _client(instance)
    records = await _queue_records(client, "includeMovie")
    items = [_brief_queue_item(x, detailed) for x in records if (only_stuck is False or _is_stuck(x))]
    return {"count": len(items), "items": items}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def radarr_delete_moviefile(
    movie_id: int, confirm: bool = False, trigger_import: bool = True,
    expected_file_id: Optional[int] = None,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> dict:
    """Delete a movie's current file so a blocked/pending replacement can import.

    GUARDED WRITE. This is the delete-then-import step for quality swaps Radarr
    won't auto-downgrade (e.g. replacing a Remux with a smaller BluRay/WEB-DL):
    Radarr refuses to import the new file over a higher-ranked existing one, so
    the old file has to be removed first.

    Safety: with `confirm=False` (the default) this deletes NOTHING. It returns a
    preview of exactly what *would* be deleted (title, path, quality, size) plus
    whether a matching download is waiting in the queue. Re-call with
    `confirm=True` to actually delete. Only ever touches the single `movie_id`
    given — never a bulk/library operation. Pass the preview's fileId as
    expected_file_id when confirming. Without it the current file is deleted
    even if it changed since preview (legacy behavior).

    `trigger_import=True` (default) fires RefreshMonitoredDownloads afterward so a
    completed replacement already in the queue imports without waiting for the
    next scan.
    """
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=True)
    movie = await client.get(f"movie/{movie_id}")
    title = f"{movie.get('title')} ({movie.get('year')})"
    mf = movie.get("movieFile") or {}
    file_id = mf.get("id") or movie.get("movieFileId")

    qrecords = await _queue_records(client, "includeMovie")
    pending = [
        {
            "title": x.get("title"),
            "state": x.get("trackedDownloadState"),
            "status": x.get("trackedDownloadStatus"),
        }
        for x in qrecords
        if x.get("movieId") == movie_id or (x.get("movie") or {}).get("id") == movie_id
    ]

    if not movie.get("hasFile") or not file_id:
        return {
            "movie": title,
            "movieId": movie_id,
            "action": "none",
            "reason": "Movie has no current file to delete.",
            "pendingInQueue": pending,
        }

    preview = {
        "movie": title,
        "movieId": movie_id,
        "fileId": file_id,
        "path": mf.get("relativePath") or mf.get("path"),
        "quality": (((mf.get("quality") or {}).get("quality")) or {}).get("name"),
        "sizeGB": round((mf.get("size") or 0) / (1024 ** 3), 2),
        "pendingInQueue": pending,
    }

    if not confirm:
        if instance:
            preview["preview_instance"] = instance
        preview["action"] = "preview"
        preview["note"] = "Nothing deleted. Re-call with confirm=True and expected_file_id set to fileId."
        return preview

    if expected_file_id is not None and expected_file_id != file_id:
        return {
            **preview, "action": "error", "expectedFileId": expected_file_id,
            "note": "The movie file changed. Nothing deleted. Preview again.",
        }
    status = await client.delete(f"moviefile/{file_id}")
    result = {**preview, "action": "deleted", "deleteHttpStatus": status}
    if trigger_import:
        try:
            cmd = await client.post(
                "command", json={"name": "RefreshMonitoredDownloads"}
            )
            result["importTriggered"] = {
                "commandId": cmd.get("id"),
                "status": cmd.get("status"),
            }
        except Exception as e:  # noqa: BLE001
            result["importTriggered"] = {"error": str(e)}
    return result


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_interactive_search(
    movie_id: int, quality: Optional[str] = None, limit: Annotated[int, Field(ge=1, le=1000)] = 30,
    instance: Optional[str] = None,
) -> dict:
    """Interactive/manual release search for a movie (READ-ONLY).

    Returns candidate releases in Radarr's ranked order (best first) with quality,
    size, protocol, seeders, indexer, custom-format score, and any rejection reasons
    — plus each release's `guid` and `indexerId` to hand to `radarr_grab_release`.
    `quality` filters by substring on the quality name (e.g. "1080p", "2160p",
    "Bluray"). Use this to pick a SPECIFIC release instead of letting the profile
    auto-grab — e.g. choosing a 1080p SDR over a Dolby-Vision WEB-DL.
    """
    if not 1 <= limit <= 1000:
        raise ValueError("Use limit from 1 to 1000")
    client = _client(instance)
    data = await client.get("release", params={"movieId": movie_id})
    rels = [_brief_release(r) for r in data]
    if quality:
        ql = quality.lower()
        rels = [r for r in rels if ql in (r["quality"] or "").lower()]
    return {"count": len(rels), "releases": rels[:limit]}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def radarr_grab_release(
    guid: str, indexer_id: int, confirm: bool = False, title: Optional[str] = None,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> dict:
    """Grab (send to the download client) a SPECIFIC release from radarr_interactive_search.

    GUARDED WRITE. With `confirm=False` (default) it grabs NOTHING — it echoes back
    the guid/indexerId (and optional title) it would push, so you can eyeball the pick.
    Re-call with `confirm=True` to actually send it to SAB/qBit. Pass `guid` and
    `indexer_id` exactly as returned by the search. This overrides the quality
    profile's automatic choice (e.g. force a 1080p when the profile prefers 2160p).
    NOTE: Radarr's grab response status is unreliable — verify with radarr_queue.
    """
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=True)
    if not confirm:
        return {
            **({"preview_instance": instance} if instance else {}),
            "action": "preview",
            "note": "Nothing grabbed. Re-call with confirm=True to send this release.",
            "guid": guid,
            "indexerId": indexer_id,
            "title": title,
        }
    r = await client.post("release", json={"guid": guid, "indexerId": indexer_id})
    return {
        "action": "grabbed",
        "guid": guid,
        "indexerId": indexer_id,
        "title": title,
        "result": r if isinstance(r, dict) else {"ok": True},
        "verify": "Check radarr_queue to confirm it landed.",
    }


# ============================================================================
# RADARR (Movies) — new management tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_quality_profiles(instance: Optional[str] = None) -> list[dict]:
    """List Radarr quality profiles (READ-ONLY) as [{id, name}]."""
    data = await _client(instance).get("qualityprofile")
    return [{"id": p.get("id"), "name": p.get("name")} for p in data]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_root_folders(instance: Optional[str] = None) -> list[dict]:
    """List Radarr root folders (READ-ONLY) as [{id, path, freeSpace}]."""
    data = await _client(instance).get("rootfolder")
    return [
        {"id": f.get("id"), "path": f.get("path"), "freeSpace": f.get("freeSpace")}
        for f in data
    ]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_tags(instance: Optional[str] = None) -> list[dict]:
    """List Radarr tags (READ-ONLY) as [{id, label}]."""
    data = await _client(instance).get("tag")
    return [{"id": t.get("id"), "label": t.get("label")} for t in data]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def radarr_add_tag(label: str, instance: Optional[str] = None) -> dict:
    """Create a new Radarr tag. WRITE ACTION. Returns the created {id, label}."""
    r = await _client(instance, write=True).post("tag", json={"label": label})
    return {"id": r.get("id"), "label": r.get("label")}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_movie_detail(movie_id: int, instance: Optional[str] = None) -> dict:
    """Full detail for one movie (READ-ONLY): title, year, monitored, hasFile,
    path, current quality and on-disk size."""
    m = await _client(instance).get(f"movie/{movie_id}")
    mf = m.get("movieFile") or {}
    return {
        "id": m.get("id"),
        "title": m.get("title"),
        "year": m.get("year"),
        "monitored": m.get("monitored"),
        "hasFile": m.get("hasFile"),
        "path": m.get("path"),
        "qualityProfileId": m.get("qualityProfileId"),
        "quality": (((mf.get("quality") or {}).get("quality")) or {}).get("name"),
        "sizeGB": round((mf.get("size") or 0) / (1024 ** 3), 2) if mf.get("size") else None,
    }


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def radarr_edit_movie(
    movie_id: int,
    monitored: Optional[bool] = None,
    quality_profile_id: Optional[int] = None,
    confirm: bool = False,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> dict:
    """Edit movie-level settings (monitored on/off, quality profile).

    GUARDED WRITE. Only the provided fields change. With confirm=False (default)
    changes NOTHING — returns a before/after preview. Re-call with confirm=True to
    apply via PUT movie/{id}.
    """
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=True)
    m = await client.get(f"movie/{movie_id}")
    changes = {}
    if monitored is not None and monitored != m.get("monitored"):
        changes["monitored"] = {"from": m.get("monitored"), "to": monitored}
    if quality_profile_id is not None and quality_profile_id != m.get("qualityProfileId"):
        changes["qualityProfileId"] = {"from": m.get("qualityProfileId"), "to": quality_profile_id}
    preview = {"movieId": movie_id, "title": m.get("title"), "changes": changes}
    if not confirm:
        if instance:
            preview["preview_instance"] = instance
        preview["action"] = "preview"
        preview["note"] = "Nothing changed. Re-call with confirm=True to apply."
        return preview
    if monitored is not None:
        m["monitored"] = monitored
    if quality_profile_id is not None:
        m["qualityProfileId"] = quality_profile_id
    updated = await client.put(f"movie/{movie_id}", json=m)
    body = updated if isinstance(updated, dict) and updated else m
    return {
        "action": "updated",
        "movieId": movie_id,
        "title": body.get("title"),
        "monitored": body.get("monitored"),
        "qualityProfileId": body.get("qualityProfileId"),
    }


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
async def radarr_add_movie(
    tmdb_id: int,
    quality_profile_id: int,
    root_folder_path: str,
    monitored: bool = True,
    search_for_movie: bool = False,
    confirm: bool = False,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> dict:
    """Add a new movie to Radarr by TMDB id.

    GUARDED WRITE. Looks the movie up via movie/lookup?term=tmdb:{id}, fills in
    qualityProfileId / rootFolderPath / monitored / addOptions, then (with
    confirm=True) POSTs it. With confirm=False (default) adds NOTHING and returns a
    preview. `search_for_movie=True` kicks off an immediate search after adding.
    """
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=True)
    matches = await client.get("movie/lookup", params={"term": f"tmdb:{tmdb_id}"})
    if not matches:
        return {"action": "none", "reason": f"No movie found for tmdb:{tmdb_id}."}
    payload = matches[0] if isinstance(matches, list) else matches
    payload["qualityProfileId"] = quality_profile_id
    payload["rootFolderPath"] = root_folder_path
    payload["monitored"] = monitored
    payload["addOptions"] = {"searchForMovie": search_for_movie}
    preview = {
        "tmdbId": tmdb_id,
        "title": payload.get("title"),
        "year": payload.get("year"),
        "qualityProfileId": quality_profile_id,
        "rootFolderPath": root_folder_path,
        "monitored": monitored,
        "searchForMovie": search_for_movie,
    }
    if not confirm:
        if instance:
            preview["preview_instance"] = instance
        preview["action"] = "preview"
        preview["note"] = "Nothing added. Re-call with confirm=True to add this movie."
        return preview
    r = await client.post("movie", json=payload)
    return {"action": "added", "id": r.get("id"), "title": r.get("title"), "year": r.get("year")}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def radarr_delete_movie(
    movie_id: int, delete_files: bool = False, confirm: bool = False,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> dict:
    """Remove a movie from Radarr, optionally deleting its file.

    GUARDED WRITE. With confirm=False (default) deletes NOTHING — returns a preview
    (title, path, hasFile, whether files would be deleted). Re-call with
    confirm=True to DELETE movie/{id}?deleteFiles={bool}.
    """
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=True)
    m = await client.get(f"movie/{movie_id}")
    preview = {
        "movieId": movie_id,
        "title": f"{m.get('title')} ({m.get('year')})",
        "path": m.get("path"),
        "hasFile": m.get("hasFile"),
        "deleteFiles": delete_files,
    }
    if not confirm:
        if instance:
            preview["preview_instance"] = instance
        preview["action"] = "preview"
        preview["note"] = "Nothing deleted. Re-call with confirm=True to remove this movie."
        return preview
    status = await client.delete(
        f"movie/{movie_id}", params={"deleteFiles": str(delete_files).lower()}
    )
    return {**preview, "action": "deleted", "deleteHttpStatus": status}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def radarr_queue_remove(
    queue_ids: list[int],
    remove_from_client: bool = True,
    blocklist: bool = True,
    confirm: bool = False,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> dict:
    """Remove items from the Radarr download queue by queue id.

    GUARDED WRITE. With confirm=False (default) removes NOTHING — returns a preview
    of the matched queue items. Re-call with confirm=True to remove them via
    queue/bulk (removeFromClient / blocklist query params control whether the
    download is also deleted from the client and the release blocklisted).
    If any requested ID is missing, nothing is removed.
    """
    if not queue_ids:
        raise ValueError("queue_ids must contain at least one ID")
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=True)
    records = await _queue_records(client, "includeMovie")
    matched = [_brief_queue_item(x) for x in records if x.get("id") in queue_ids]
    preview = {
        "queueIds": queue_ids,
        "matched": len(matched),
        "items": matched,
        "removeFromClient": remove_from_client,
        "blocklist": blocklist,
    }
    missing = sorted(set(queue_ids) - {item["id"] for item in matched})
    if missing:
        return {
            **preview,
            "action": "error" if confirm else "preview",
            "missingIds": missing,
            "note": "Nothing removed. Check the missing queue IDs and retry.",
        }
    if not confirm:
        if instance:
            preview["preview_instance"] = instance
        preview["action"] = "preview"
        preview["note"] = "Nothing removed. Re-call with confirm=True to remove these items."
        return preview
    status = await client.delete(
        "queue/bulk",
        json={"ids": queue_ids},
        params={
            "removeFromClient": str(remove_from_client).lower(),
            "blocklist": str(blocklist).lower(),
        },
    )
    return {**preview, "action": "removed", "deleteHttpStatus": status}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_history(movie_id: Optional[int] = None, limit: Annotated[int, Field(ge=1, le=1000)] = 30, instance: Optional[str] = None) -> dict:
    """Recent Radarr history (grabs, imports, deletions). READ-ONLY.

    Without `movie_id` returns global recent history; with it, history scoped to
    that movie. Returns brief rows: date, eventType, sourceTitle, quality, movieId.
    """
    if not 1 <= limit <= 1000:
        raise ValueError("Use limit from 1 to 1000")
    client = _client(instance)
    if movie_id is not None:
        data = await client.get("history/movie", params={"movieId": movie_id})
        records = data if isinstance(data, list) else data.get("records", [])
    else:
        data = await client.get("history", params={"pageSize": limit, "sortKey": "date", "sortDirection": "descending"})
        records = _records(data)
    out = []
    for h in records[:limit]:
        q = (((h.get("quality") or {}).get("quality")) or {}).get("name")
        out.append(
            {
                "date": h.get("date"),
                "eventType": h.get("eventType"),
                "sourceTitle": h.get("sourceTitle"),
                "quality": q,
                "movieId": h.get("movieId"),
            }
        )
    return {"count": len(out), "history": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def radarr_custom_formats(
    apply_dv_avoidance: bool = False,
    dv_score: int = -10000,
    confirm: bool = False,
    instance: Optional[str] = None, preview_instance: Optional[str] = None,
) -> Any:
    """List Radarr custom formats, or set up Dolby Vision avoidance.

    Default (apply_dv_avoidance=False): READ-ONLY list of custom formats.

    apply_dv_avoidance=True: idempotently create a "Dolby Vision" custom format
    (matching dv/dovi/dolby vision in the release title) if one doesn't exist,
    then set it to `dv_score` (default -10000) across every quality profile. A
    deeply negative score makes Radarr reject Dolby Vision releases, so the stack
    stops preferring or auto-upgrading to DV remuxes (which can show a green/pink
    tint on non-DV playback). GUARDED WRITE: confirm=False returns a plan and
    changes nothing; confirm=True creates the format and updates the profiles.
    """
    client = _client(instance, confirm=confirm, preview_instance=preview_instance, write=apply_dv_avoidance)
    if not apply_dv_avoidance:
        return await client.get("customformat")

    cfs = await client.get("customformat")
    existing = next((c for c in cfs if str(c.get("name", "")).lower() == "dolby vision"), None)
    dv_spec = {
        "name": "Dolby Vision",
        "includeCustomFormatWhenRenaming": False,
        "specifications": [
            {
                "name": "Dolby Vision",
                "implementation": "ReleaseTitleSpecification",
                "negate": False,
                "required": True,
                "fields": [{"name": "value", "value": r"\b(dv|dovi|dolby[ ._-]?vision)\b"}],
            }
        ],
    }
    profiles = await client.get("qualityprofile")
    cf_id = existing.get("id") if existing else None
    plan = []
    for p in profiles:
        items = p.get("formatItems", []) or []
        cur = next((it for it in items if it.get("format") == cf_id), None) if cf_id else None
        frm = cur.get("score") if cur else None
        if frm != dv_score:
            plan.append({"profile": p.get("name"), "from": frm, "to": dv_score})

    if not confirm:
        return {
            **({"preview_instance": instance} if instance else {}),
            "action": "preview",
            "customFormat": "Dolby Vision" if existing else "Dolby Vision (will be created)",
            "regex": dv_spec["specifications"][0]["fields"][0]["value"],
            "score": dv_score,
            "profileChanges": plan,
            "note": "Nothing changed. Re-call with confirm=True to apply.",
        }

    created = False
    if not existing:
        existing = await client.post("customformat", json=dv_spec)
        cf_id = existing.get("id")
        created = True
    updated = []
    for p in profiles:
        items = p.get("formatItems", []) or []
        cur = next((it for it in items if it.get("format") == cf_id), None)
        if cur is not None and cur.get("score") == dv_score:
            continue
        if cur is None:
            items.append({"format": cf_id, "name": "Dolby Vision", "score": dv_score})
        else:
            cur["score"] = dv_score
        p["formatItems"] = items
        await client.put(f"qualityprofile/{p['id']}", json=p)
        updated.append(p.get("name"))
    return {
        "action": "applied",
        "customFormat": "Dolby Vision",
        "created": created,
        "score": dv_score,
        "profilesUpdated": updated,
    }


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_explain_rejections(movie_id: int, instance: Optional[str] = None) -> dict:
    """Run a live interactive search without grabbing. Count the top 20 rejection
    reasons across all releases. A release can have several reasons. A non-rejected
    release is not guaranteed to be downloaded."""
    if movie_id <= 0:
        raise ValueError("Supply a positive movie ID")
    client = _client(instance)
    results = await client.get("release", params={"movieId": movie_id})
    return _rejection_summary(results)

@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def radarr_analyze_quality_profile(profile_id: int, instance: Optional[str] = None) -> dict:
    """Explain a profile's allowed qualities, upgrade cutoff and custom format scores.
    Checks configuration only. Release-specific matching still requires interactive search."""
    if profile_id <= 0:
        raise ValueError("Supply a positive quality profile ID")
    client = _client(instance)
    profile = await client.get(f"qualityprofile/{profile_id}")
    allowed = []
    cutoff = None
    for item in profile.get("items") or []:
        quality = item.get("quality") or item
        name = quality.get("name")
        if item.get("allowed"):
            allowed.append(name)
        if quality.get("id") == profile.get("cutoff"):
            cutoff = name
    scores = [
        {"name": fmt.get("name"), "score": fmt["score"]}
        for fmt in profile.get("formatItems") or [] if fmt.get("score")
    ]
    minimum = profile.get("minFormatScore")
    warnings = []
    if not allowed:
        warnings.append("No quality is enabled. Check the profile's allowed qualities.")
    if profile.get("upgradeAllowed") and cutoff not in allowed:
        warnings.append("Check the upgrade cutoff against the enabled qualities.")
    ceiling = sum(max(0, fmt["score"]) for fmt in scores)
    if profile.get("upgradeAllowed") and (profile.get("cutoffFormatScore") or 0) > ceiling:
        warnings.append("The upgrade score target exceeds all positive scores combined.")
    if minimum is not None and ceiling < minimum:
        warnings.append("Even all positive custom format scores together fall below the minimum.")
    return {
        "name": profile.get("name"), "allowed": allowed, "cutoff": cutoff,
        "upgrades": profile.get("upgradeAllowed"), "minimumScore": minimum,
        "upgradeUntilScore": profile.get("cutoffFormatScore"),
        "minimumUpgradeGain": profile.get("minUpgradeFormatScore"),
        "nonZeroScores": scores, "warnings": warnings,
    }
