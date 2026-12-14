"""Jellyfin (Media server) tools — READ-ONLY.

Jellyfin's REST API lives at the server root (no /api/vX prefix) and uses the
`X-Emby-Token` auth header; the client for it is built in config.py. These tools
let us confirm hardware transcoding config, watch live playback sessions (and
whether/why they're transcoding), and inventory items whose only subtitles are
image-based PGS (which force a transcode and need an external SRT first).
"""
from __future__ import annotations

import asyncio
import urllib.parse
from typing import Annotated, Any, Literal, Optional

from pydantic import BeforeValidator

from mcp.types import ToolAnnotations
from mcp_instance import mcp

import config
from tools.common import _require


# Codec buckets used by the PGS inventory scan.
_PGS_CODECS = {"pgssub", "hdmv_pgs_subtitle", "pgs"}
_TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "vtt"}

# Fields trimmed from System/Configuration/encoding that matter for confirming
# a working hardware transcode.
_ENCODING_FIELDS = [
    "HardwareAccelerationType",
    "EnableHardwareEncoding",
    "AllowHevcEncoding",
    "AllowAv1Encoding",
    "EnableTonemapping",
    "EnableVppTonemapping",
    "TonemappingAlgorithm",
    "HardwareDecodingCodecs",
    "EnableDecodingColorDepth10Hevc",
    "EncoderPreset",
    "EnableThrottling",
]


# ============================================================================
# JELLYFIN (Media server) — read-only
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyfin_encoding_config() -> dict:
    """Jellyfin transcoding/encoding configuration (READ-ONLY).

    GETs System/Configuration/encoding and returns a trimmed view of the fields
    that confirm hardware transcode is set up (accel type, HEVC/AV1 encoding,
    tonemapping, decode codecs, encoder preset, throttling). `raw_keys` lists all
    keys present so you can see anything not surfaced here.
    """
    cfg = await _require(config.JELLYFIN, "Jellyfin").get("System/Configuration/encoding")
    out: dict = {k: cfg.get(k) for k in _ENCODING_FIELDS if k in cfg}
    out["raw_keys"] = sorted(cfg.keys()) if isinstance(cfg, dict) else []
    return out


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyfin_sessions() -> dict:
    """Active Jellyfin playback sessions (READ-ONLY).

    GETs Sessions and returns only sessions with something playing. Each entry
    shows the user/client/device, the item, and the PlayMethod
    (DirectPlay/DirectStream/Transcode). When a transcode is in progress the
    `transcode` block reports the target codecs/container/bitrate, completion %,
    whether video/audio are being passed through directly, and the
    TranscodeReasons — i.e. exactly why the stream is transcoding.
    """
    sessions = await _require(config.JELLYFIN, "Jellyfin").get("Sessions")
    out = []
    for s in sessions or []:
        npi = s.get("NowPlayingItem")
        if not npi:
            continue
        item = {"name": npi.get("Name"), "type": npi.get("Type")}
        if npi.get("ParentIndexNumber") is not None:
            item["season"] = npi.get("ParentIndexNumber")
        if npi.get("IndexNumber") is not None:
            item["episode"] = npi.get("IndexNumber")
        if npi.get("SeriesName"):
            item["series"] = npi.get("SeriesName")
        entry: dict = {
            "user": s.get("UserName"),
            "client": s.get("Client"),
            "device": s.get("DeviceName"),
            "item": item,
            "playMethod": s.get("PlayMethod"),
        }
        ti = s.get("TranscodingInfo")
        if ti:
            entry["transcode"] = {
                "isVideoDirect": ti.get("IsVideoDirect"),
                "isAudioDirect": ti.get("IsAudioDirect"),
                "videoCodec": ti.get("VideoCodec"),
                "audioCodec": ti.get("AudioCodec"),
                "container": ti.get("Container"),
                "bitrate": ti.get("Bitrate"),
                "completionPercentage": ti.get("CompletionPercentage"),
                "transcodeReasons": ti.get("TranscodeReasons"),
            }
        out.append(entry)
    return {"playing": len(out), "sessions": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyfin_pgs_scan(
    item_type: str = "both",
    only_missing_text: bool = False,
    limit: int = 500,
) -> dict:
    """Inventory library items that carry image-based PGS subtitles (READ-ONLY).

    PGS (Blu-ray) subtitles are bitmap, so burning them in forces a video
    transcode; the fix is to add an external text SRT before stripping PGS. This
    walks the library via Items (paginated) and flags every item with an embedded
    PGS subtitle track, noting whether it already has a text subtitle.

    Args:
      item_type: "movies", "episodes", or "both" (default) — which item types.
      only_missing_text: if True, return only PGS items that LACK a text sub
        (the ones that still need an SRT before PGS can be stripped).
      limit: max item entries returned (default 500). The scan still walks the
        whole library (up to an internal 20000-item safety cap) for accurate
        counts; only the returned `items` list is capped.
    """
    client = _require(config.JELLYFIN, "Jellyfin")

    type_map = {"movies": "Movie", "episodes": "Episode", "both": "Movie,Episode"}
    include_types = type_map.get(item_type, "Movie,Episode")

    page = 500
    start = 0
    safety_cap = 20000
    scanned = 0
    pgs_items: list[dict] = []
    pgs_missing_text = 0

    while start < safety_cap:
        data = await client.get(
            "Items",
            params={
                "Recursive": "true",
                "IncludeItemTypes": include_types,
                "Fields": "MediaSources",
                "IsVirtualItem": "false",
                "Filters": "IsNotFolder",
                "StartIndex": start,
                "Limit": page,
            },
        )
        batch = (data or {}).get("Items", []) if isinstance(data, dict) else (data or [])
        if not batch:
            break

        for it in batch:
            scanned += 1
            sources = it.get("MediaSources") or []
            has_pgs = False
            has_text_sub = False
            pgs_langs: list = []
            text_langs: list = []
            for src in sources:
                for st in src.get("MediaStreams") or []:
                    if st.get("Type") != "Subtitle":
                        continue
                    codec = (st.get("Codec") or "").lower()
                    is_external = bool(st.get("IsExternal"))
                    if codec in _PGS_CODECS and not is_external:
                        has_pgs = True
                        if st.get("Language"):
                            pgs_langs.append(st.get("Language"))
                    if codec in _TEXT_CODECS or (is_external and codec in _TEXT_CODECS):
                        has_text_sub = True
                        if st.get("Language"):
                            text_langs.append(st.get("Language"))
            if not has_pgs:
                continue
            if not has_text_sub:
                pgs_missing_text += 1
            if only_missing_text and has_text_sub:
                continue
            path = sources[0].get("Path") if sources else None
            pgs_items.append(
                {
                    "name": it.get("Name"),
                    "type": it.get("Type"),
                    "id": it.get("Id"),
                    "path": path,
                    "has_text_sub": has_text_sub,
                    "pgs_languages": pgs_langs,
                    "text_sub_langs": text_langs,
                }
            )

        if len(batch) < page:
            break
        start += page

    return {
        "scanned": scanned,
        "pgs_count": len(pgs_items),
        "pgs_missing_text": pgs_missing_text,
        "items": pgs_items[:limit],
    }


# ============================================================================
# JELLYFIN — artwork coverage (find & fix missing posters/backdrops)
# ============================================================================
# Jellyfin shows a blank tile when an item has no Primary (poster) image. These
# tools sweep the library for items missing art and queue a provider refresh
# (TMDB etc.) to fill it in. Refresh is Jellyfin's POST Items/{id}/Refresh action
# endpoint (query params, empty body), fired via the token-only post_raw.
ArtworkItems = Literal["movies", "series", "episodes", "both"]
ArtworkType = Annotated[
    Literal["primary", "backdrop", "any"],
    BeforeValidator(lambda value: value.lower() if isinstance(value, str) else value),
]
_IMG_TYPE_MAP = {
    "movies": "Movie",
    "series": "Series",
    "both": "Movie,Series",
    "episodes": "Episode",
}


async def _iter_items(client, include_types: str, page: int = 500, safety_cap: int = 50000):
    """Yield library items (paginated) with the fields needed to judge art coverage."""
    start = 0
    while start < safety_cap:
        data = await client.get(
            "Items",
            params={
                "Recursive": "true",
                "IncludeItemTypes": include_types,
                "IsVirtualItem": "false",
                "Fields": "ProductionYear,Path",
                "EnableImageTypes": "Primary,Backdrop,Thumb",
                "StartIndex": start,
                "Limit": page,
            },
        )
        batch = (data or {}).get("Items", []) if isinstance(data, dict) else (data or [])
        if not batch:
            break
        for it in batch:
            yield it
        if len(batch) < page:
            break
        start += page


async def _collect_missing(client, item_type: str, image_type: str):
    if item_type not in _IMG_TYPE_MAP:
        raise ValueError("Unknown Jellyfin item_type")
    want = image_type.lower() if isinstance(image_type, str) else None
    if want not in ("primary", "backdrop", "any"):
        raise ValueError("Unknown Jellyfin image_type")
    include_types = _IMG_TYPE_MAP[item_type]
    scanned = 0
    missing: list[dict] = []
    async for it in _iter_items(client, include_types):
        scanned += 1
        tags = it.get("ImageTags") or {}
        has_primary = bool(tags.get("Primary"))
        has_backdrop = bool(it.get("BackdropImageTags"))
        if want == "primary":
            if has_primary:
                continue
            miss = ["primary"]
        elif want == "backdrop":
            if has_backdrop:
                continue
            miss = ["backdrop"]
        else:  # "any"
            miss = []
            if not has_primary:
                miss.append("primary")
            if not has_backdrop:
                miss.append("backdrop")
            if not miss:
                continue
        missing.append(
            {
                "name": it.get("Name"),
                "type": it.get("Type"),
                "id": it.get("Id"),
                "year": it.get("ProductionYear"),
                "missing": miss,
            }
        )
    return scanned, missing, want


async def _refresh_item(client, item_id: str, replace_images: bool, replace_metadata: bool):
    """Queue a Jellyfin provider refresh for one item (action endpoint, empty POST)."""
    path = (
        f"Items/{item_id}/Refresh?"
        f"metadataRefreshMode={'FullRefresh' if replace_metadata else 'Default'}"
        f"&imageRefreshMode=FullRefresh"
        f"&replaceAllMetadata={'true' if replace_metadata else 'false'}"
        f"&replaceAllImages={'true' if replace_images else 'false'}"
    )
    return await client.post_raw(path)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def jellyfin_missing_images(
    item_type: ArtworkItems = "both",
    image_type: ArtworkType = "primary",
    limit: int = 1000,
) -> dict:
    """Find library items missing artwork — the usual cause of a blank tile (READ-ONLY).

    Walks the whole library (paginated) and flags items with no image of the
    requested type.

    Args:
      item_type: "movies", "series", "both" (default = Movie+Series), or "episodes".
        (Episodes often legitimately lack a unique thumbnail, so they're excluded
        from the default.)
      image_type: "primary" (poster - default), "backdrop", or "any".
      limit: max entries returned; the scan still counts the whole library.

    Each entry: {name, type, id, year, missing:[...]}. Feed `id` to
    jellyfin_refresh_item, or fix everything at once with jellyfin_refresh_missing.
    """
    client = _require(config.JELLYFIN, "Jellyfin")
    scanned, missing, want = await _collect_missing(client, item_type, image_type)
    return {
        "scanned": scanned,
        "missing_count": len(missing),
        "image_type": want,
        "items": missing[:limit],
    }


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def jellyfin_refresh_item(
    item_id: Optional[str] = None,
    series_name: Optional[str] = None,
    replace_images: bool = False,
    replace_metadata: bool = False,
    action: str = "refresh",
    season: Optional[int] = None,
    image_url: Optional[str] = None,
    provider: Optional[str] = None,
    limit: int = 12,
    confirm: bool = False,
) -> dict:
    """Refresh a Jellyfin item's metadata/images, OR inspect & set per-SEASON posters.

    Identify the show by `item_id` or `series_name` (looks a Series up by name).

    action="refresh" (default): queue a metadata + image refresh. replace_images=True
      overwrites ALL images (else only missing); replace_metadata=True overwrites text
      too. Refreshing a series cascades to its seasons/episodes. GUARDED (confirm=True).
    action="list_seasons": list the series' seasons (number, id, whether each has a poster).
    action="list_posters": with `season`, list candidate Primary posters for that season
      from Jellyfin's providers — each with an index, provider, language, rating, pixel
      size and preview URL. Optional `provider` filter ("TheMovieDb"/"TheTVDB"); `limit`
      caps results.
    action="set_poster": with `season` + `image_url`, download that exact image and set it
      as the season's poster. GUARDED (confirm=True). Use it to fix mismatched season art.
    """
    client = _require(config.JELLYFIN, "Jellyfin")

    if action in ("list_seasons", "list_posters", "set_poster"):
        s = await _find_series(client, series_name) if series_name else None
        if not s and item_id:
            s = {"id": item_id, "name": series_name or item_id}
        if not s:
            return {"action": "error", "detail": f"No Series matching {series_name!r}."}
        series_id = s["id"]
        data = await client.get(
            "Items", params={"ParentId": series_id, "IncludeItemTypes": "Season"}
        )
        items = (data or {}).get("Items", []) if isinstance(data, dict) else (data or [])
        seasons = [
            {
                "season": it.get("IndexNumber"),
                "id": it.get("Id"),
                "name": it.get("Name"),
                "hasPrimary": bool((it.get("ImageTags") or {}).get("Primary")),
            }
            for it in items
        ]
        seasons.sort(key=lambda x: (x["season"] is None, x["season"] if x["season"] is not None else 0))

        if action == "list_seasons":
            return {"series": s, "seasons": seasons}

        target = next((se for se in seasons if se["season"] == season), None)
        if not target:
            return {"action": "error", "detail": f"Season {season} not found.", "seasons": seasons}
        season_id = target["id"]

        if action == "list_posters":
            params = {"type": "Primary", "limit": 50}
            if provider:
                params["providerName"] = provider
            ri = await client.get(f"Items/{season_id}/RemoteImages", params=params)
            imgs = (ri or {}).get("Images", []) if isinstance(ri, dict) else []
            out = [
                {
                    "i": i,
                    "provider": im.get("ProviderName"),
                    "lang": im.get("Language"),
                    "rating": im.get("CommunityRating"),
                    "w": im.get("Width"),
                    "h": im.get("Height"),
                    "url": im.get("Url"),
                }
                for i, im in enumerate(imgs[:limit])
            ]
            return {"series": s, "season": season, "season_id": season_id,
                    "candidate_count": len(imgs), "candidates": out}

        if not image_url:
            return {"action": "error", "detail": "set_poster needs image_url."}
        plan = {"series": s["name"], "season": season, "season_id": season_id, "image_url": image_url}
        if not confirm:
            return {"action": "preview", "note": "Re-call with confirm=True to set this poster.", "params": plan}
        path = (
            f"Items/{season_id}/RemoteImages/Download"
            f"?type=Primary&imageUrl={urllib.parse.quote(image_url, safe='')}"
        )
        try:
            await client.post_raw(path)
        except Exception as e:  # noqa: BLE001
            return {"action": "error", "detail": str(e), "params": plan}
        return {"action": "set", "params": plan}

    if action != "refresh":
        return {"action": "error", "detail": f"Unknown action: {action!r}."}

    matched = None
    if not item_id:
        if not series_name:
            return {"action": "error", "detail": "Provide item_id or series_name."}
        matched = await _find_series(client, series_name)
        if not matched:
            return {"action": "error", "detail": f"No Series matching {series_name!r} found in Jellyfin."}
        item_id = matched["id"]
    plan = {"item_id": item_id, "matched_series": matched,
            "replace_images": replace_images, "replace_metadata": replace_metadata}
    if not confirm:
        return {"action": "preview", "note": "Nothing sent. Re-call with confirm=True to queue the refresh.", "params": plan}
    try:
        await _refresh_item(client, item_id, replace_images, replace_metadata)
    except Exception as e:  # noqa: BLE001
        return {"action": "error", "detail": str(e), "params": plan}
    return {"action": "queued", "params": plan}


async def _find_series(client, name: str):
    """Resolve a Series name to its Jellyfin {id,name,year} (exact match preferred)."""
    data = await client.get(
        "Items",
        params={
            "Recursive": "true",
            "IncludeItemTypes": "Series",
            "searchTerm": name,
            "Fields": "ProductionYear",
            "Limit": 50,
        },
    )
    items = (data or {}).get("Items", []) if isinstance(data, dict) else (data or [])
    if not items:
        return None
    key = name.strip().lower()
    exact = [it for it in items if (it.get("Name") or "").strip().lower() == key]
    pick = (exact or items)[0]
    return {"id": pick.get("Id"), "name": pick.get("Name"), "year": pick.get("ProductionYear")}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def jellyfin_refresh_missing(
    item_type: ArtworkItems = "both",
    image_type: ArtworkType = "primary",
    replace_images: bool = False,
    max_items: int = 300,
    confirm: bool = False,
) -> dict:
    """Find every item missing the requested artwork and refresh them in bulk. GUARDED WRITE.

    Combines jellyfin_missing_images + jellyfin_refresh_item. confirm=False returns
    the count it WOULD refresh plus a sample; confirm=True queues a refresh on each
    (replace_images=False = fetch only missing art). `max_items` caps how many are
    queued per call so a big gap doesn't flood Jellyfin's scheduled-task queue - run
    it again to continue.
    """
    client = _require(config.JELLYFIN, "Jellyfin")
    if max_items < 0:
        raise ValueError("max_items must be non-negative")
    scanned, targets, want = await _collect_missing(client, item_type, image_type)
    if not confirm:
        return {
            "action": "preview",
            "scanned": scanned,
            "missing_count": len(targets),
            "would_refresh": min(len(targets), max_items),
            "note": "Nothing sent. Re-call with confirm=True to queue refreshes.",
            "sample": targets[:20],
        }
    queued, errors = 0, []
    for it in targets[:max_items]:
        try:
            await _refresh_item(client, it["id"], replace_images, False)
            queued += 1
            await asyncio.sleep(0.2)
        except Exception as e:  # noqa: BLE001
            errors.append({"id": it["id"], "name": it.get("name"), "error": str(e)})
    return {
        "action": "queued",
        "queued": queued,
        "remaining": max(0, len(targets) - max_items),
        "errors": errors,
    }

