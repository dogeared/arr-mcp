"""Bazarr (Subtitles) tools.

NOTE: Bazarr's API is finicky — several write endpoints expect FORM-encoded
bodies (not JSON), handled via Arr.post_form. Booleans must be sent as the
strings "True"/"False", and the EPISODE download requires BOTH seriesid and
episodeid. Download tools capture the response body on HTTP errors for
diagnosis.
"""
from __future__ import annotations

from typing import Any

import httpx

from mcp.types import ToolAnnotations
from mcp_instance import mcp

import config
from tools.common import _records, _require


def _bstr(x: bool) -> str:
    """Bazarr expects capitalized True/False in form bodies."""
    return "True" if x else "False"


# ============================================================================
# BAZARR (Subtitles) — existing tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def bazarr_status() -> Any:
    """Bazarr system status (reachability + version)."""
    return await _require(config.BAZARR, "Bazarr").get("system/status")


# ============================================================================
# BAZARR (Subtitles) — new management tools
# ============================================================================
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def bazarr_wanted_series(limit: int = 100) -> dict:
    """List episodes with wanted (missing) subtitles (READ-ONLY).

    Returns rows: seriesTitle, season, episode, episodeTitle, missing_subtitles,
    sonarrSeriesId, sonarrEpisodeId. Feed sonarrSeriesId + sonarrEpisodeId to
    bazarr_episode_subtitle_search / bazarr_download_episode_subtitle.
    """
    client = _require(config.BAZARR, "Bazarr")
    data = await client.get("episodes/wanted", params={"start": 0, "length": limit})
    rows = _records(data, "data")
    out = []
    for r in rows:
        out.append(
            {
                "seriesTitle": r.get("seriesTitle"),
                "season": r.get("season"),
                "episode": r.get("episode"),
                "episodeTitle": r.get("episodeTitle") or r.get("episode_title"),
                "missing_subtitles": r.get("missing_subtitles"),
                "sonarrSeriesId": r.get("sonarrSeriesId"),
                "sonarrEpisodeId": r.get("sonarrEpisodeId"),
            }
        )
    return {"count": len(out), "wanted": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def bazarr_wanted_movies(limit: int = 100) -> dict:
    """List movies with wanted (missing) subtitles (READ-ONLY).

    Returns rows: title, missing_subtitles, radarrId. Feed radarrId to
    bazarr_movie_subtitle_search / bazarr_download_movie_subtitle.
    """
    client = _require(config.BAZARR, "Bazarr")
    data = await client.get("movies/wanted", params={"start": 0, "length": limit})
    rows = _records(data, "data")
    out = []
    for r in rows:
        out.append(
            {
                "title": r.get("title"),
                "missing_subtitles": r.get("missing_subtitles"),
                "radarrId": r.get("radarrId"),
            }
        )
    return {"count": len(out), "wanted": out}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def bazarr_movie_subtitle_search(radarr_id: int) -> Any:
    """Search providers for available subtitles for a movie (READ-ONLY).

    Returns candidate subtitles; each carries the `subtitle`, `provider`,
    `original_format`, `hi` and `forced` values needed by
    bazarr_download_movie_subtitle.
    """
    return await _require(config.BAZARR, "Bazarr").get(
        "providers/movies", params={"radarrid": radarr_id}
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
async def bazarr_episode_subtitle_search(sonarr_episode_id: int) -> Any:
    """Search providers for available subtitles for an episode (READ-ONLY).

    Returns candidate subtitles; each carries the `subtitle`, `provider`,
    `original_format`, `hi` and `forced` values needed by
    bazarr_download_episode_subtitle.
    """
    return await _require(config.BAZARR, "Bazarr").get(
        "providers/episodes", params={"episodeid": sonarr_episode_id}
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def bazarr_download_movie_subtitle(
    radarr_id: int,
    language: str,
    hi: bool,
    forced: bool,
    provider: str,
    subtitle: str,
    original_format: bool,
    confirm: bool = False,
) -> dict:
    """Download a SPECIFIC movie subtitle chosen from bazarr_movie_subtitle_search.

    GUARDED WRITE (FORM-encoded POST providers/movies). confirm=False previews;
    confirm=True downloads. Pass provider/subtitle exactly as returned by search.
    """
    client = _require(config.BAZARR, "Bazarr")
    form = {
        "radarrid": radarr_id,
        "language": language,
        "hi": _bstr(hi),
        "forced": _bstr(forced),
        "provider": provider,
        "subtitle": subtitle,
        "original_format": _bstr(original_format),
    }
    if not confirm:
        return {
            "action": "preview",
            "note": "Nothing downloaded. Re-call with confirm=True to download this subtitle.",
            "params": form,
        }
    try:
        r = await client.post_form("providers/movies", data=form)
    except httpx.HTTPStatusError as e:
        return {"action": "error", "status": e.response.status_code,
                "body": e.response.text[:500], "params": form}
    return {"action": "downloaded", "params": form, "result": r}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def bazarr_download_episode_subtitle(
    sonarr_episode_id: int,
    language: str,
    hi: bool,
    forced: bool,
    provider: str,
    subtitle: str,
    original_format: bool,
    confirm: bool = False,
) -> dict:
    """Download a SPECIFIC episode subtitle chosen from bazarr_episode_subtitle_search.

    GUARDED WRITE (FORM-encoded POST providers/episodes). Bazarr requires BOTH
    `seriesid` and `episodeid`; the seriesid is resolved automatically from Sonarr
    (GET episode/{id}.seriesId), so callers only pass the episode id. confirm=False
    previews; confirm=True downloads.
    """
    client = _require(config.BAZARR, "Bazarr")
    try:
        ep = await _require(config.SONARR, "Sonarr").get(f"episode/{sonarr_episode_id}")
        series_id = ep.get("seriesId")
    except Exception as e:  # noqa: BLE001
        return {"action": "error", "note": "could not resolve seriesId from Sonarr",
                "detail": str(e), "sonarr_episode_id": sonarr_episode_id}
    form = {
        "seriesid": series_id,
        "episodeid": sonarr_episode_id,
        "language": language,
        "hi": _bstr(hi),
        "forced": _bstr(forced),
        "provider": provider,
        "subtitle": subtitle,
        "original_format": _bstr(original_format),
    }
    if not confirm:
        return {
            "action": "preview",
            "note": "Nothing downloaded. Re-call with confirm=True to download this subtitle.",
            "params": form,
        }
    try:
        r = await client.post_form("providers/episodes", data=form)
    except httpx.HTTPStatusError as e:
        return {"action": "error", "status": e.response.status_code,
                "body": e.response.text[:500], "params": form}
    return {"action": "downloaded", "params": form, "result": r}


# ============================================================================
# BAZARR (Subtitles) — sync (ffsubsync) tools
# ============================================================================
# Sync is Bazarr's `PATCH /subtitles` action=sync. It runs ffsubsync against the
# episode/movie audio to fix a constant time offset (e.g. a subtitle timed for a
# different release). Sync requires an indexed path. The reference is optional.
async def _find_subtitle_path(
    client, endpoint: str, id_param: str, media_id: int,
    language: str, hi: bool, forced: bool, extra_params: dict | None = None,
) -> str | None:
    """Best-effort lookup of an existing subtitle's on-disk path from Bazarr.

    Return None if no indexed path can be verified. Bazarr requires a path for sync."""
    try:
        params = {id_param: media_id}
        if extra_params:
            params.update(extra_params)
        data = await client.get(endpoint, params=params)
        rows = _records(data, "data")
        for row in rows:
            for s in (row.get("subtitles") or []):
                if (
                    s.get("code2") == language
                    and bool(s.get("hi")) == hi
                    and bool(s.get("forced")) == forced
                    and s.get("path")
                ):
                    return s.get("path")
    except Exception:  # noqa: BLE001
        return None
    return None


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def bazarr_sync_episode_subtitle(
    sonarr_episode_id: int,
    language: str = "en",
    hi: bool = False,
    forced: bool = False,
    reference: str | None = None,
    max_offset_seconds: int = 60,
    confirm: bool = False,
) -> dict:
    """Re-sync an EXISTING episode subtitle to the audio via Bazarr's ffsubsync.

    GUARDED WRITE (FORM-encoded PATCH subtitles, action=sync). Fixes a constant
    time offset (subs timed for a different release). The subtitle is matched by
    episode + language (+ hi/forced); its on-disk path is looked up automatically
    and sync stops if no indexed path matches. `reference` optionally pins an audio track
    (e.g. "a:0") or a subtitle path; default lets Bazarr choose. ffsubsync can be
    slow, so a generous timeout is used. Sync requires an indexed path matching language, hi and forced.
    confirm=False previews; confirm=True syncs.
    """
    client = _require(config.BAZARR, "Bazarr")
    try:
        ep = await _require(config.SONARR, "Sonarr").get(f"episode/{sonarr_episode_id}")
        series_id = ep.get("seriesId")
    except Exception as e:  # noqa: BLE001
        return {"action": "error", "note": "could not resolve seriesId from Sonarr",
                "detail": str(e), "sonarr_episode_id": sonarr_episode_id}
    sub_path = await _find_subtitle_path(
        client, "episodes", "episodeid[]", sonarr_episode_id, language, hi, forced,
        extra_params={"seriesid[]": series_id},
    )
    form: dict[str, Any] = {
        "action": "sync",
        "language": language,
        "type": "episode",
        "id": sonarr_episode_id,
        "hi": _bstr(hi),
        "forced": _bstr(forced),
        "original_format": _bstr(False),
        "max_offset_seconds": max_offset_seconds,
    }
    if not sub_path:
        return {
            "action": "error", "resolved_path": None, "params": form,
            "note": "Cannot verify a subtitle path. Check Bazarr connectivity, indexed subtitles, language and flags.",
        }
    form["path"] = sub_path
    if reference:
        form["reference"] = reference
    if not confirm:
        return {"action": "preview",
                "note": "Nothing synced. Re-call with confirm=True to run ffsubsync.",
                "resolved_path": sub_path, "params": form}
    try:
        r = await client.patch_form("subtitles", data=form, timeout=180.0)
    except httpx.HTTPStatusError as e:
        return {"action": "error", "status": e.response.status_code,
                "body": e.response.text[:500], "params": form}
    return {"action": "synced", "params": form, "result": r}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
async def bazarr_sync_movie_subtitle(
    radarr_id: int,
    language: str = "en",
    hi: bool = False,
    forced: bool = False,
    reference: str | None = None,
    max_offset_seconds: int = 60,
    confirm: bool = False,
) -> dict:
    """Re-sync an EXISTING movie subtitle to the audio via Bazarr's ffsubsync.

    GUARDED WRITE (FORM-encoded PATCH subtitles, action=sync). Same behaviour as
    bazarr_sync_episode_subtitle but for a movie (type=movie, id=radarr_id).
    Sync requires an indexed path matching language, hi and forced.
    confirm=False previews; confirm=True syncs.
    """
    client = _require(config.BAZARR, "Bazarr")
    sub_path = await _find_subtitle_path(
        client, "movies", "radarrid[]", radarr_id, language, hi, forced,
    )
    form: dict[str, Any] = {
        "action": "sync",
        "language": language,
        "type": "movie",
        "id": radarr_id,
        "hi": _bstr(hi),
        "forced": _bstr(forced),
        "original_format": _bstr(False),
        "max_offset_seconds": max_offset_seconds,
    }
    if not sub_path:
        return {
            "action": "error", "resolved_path": None, "params": form,
            "note": "Cannot verify a subtitle path. Check Bazarr connectivity, indexed subtitles, language and flags.",
        }
    form["path"] = sub_path
    if reference:
        form["reference"] = reference
    if not confirm:
        return {"action": "preview",
                "note": "Nothing synced. Re-call with confirm=True to run ffsubsync.",
                "resolved_path": sub_path, "params": form}
    try:
        r = await client.patch_form("subtitles", data=form, timeout=180.0)
    except httpx.HTTPStatusError as e:
        return {"action": "error", "status": e.response.status_code,
                "body": e.response.text[:500], "params": form}
    return {"action": "synced", "params": form, "result": r}
