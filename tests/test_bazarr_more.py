"""Bazarr: wanted lists, provider search, episode download, ffsubsync."""
import pytest

from tools import bazarr

BAZARR = "http://bazarr.test/api"
SONARR = "http://sonarr.test/api/v3"


def form(route) -> dict:
    from urllib.parse import parse_qs
    return {k: v[0] for k, v in parse_qs(route.calls.last.request.content.decode()).items()}


async def test_wanted_series_and_movies(mock_http):
    s = mock_http.get(f"{BAZARR}/episodes/wanted").respond(json={"data": [
        {"seriesTitle": "Show", "season": 1, "episode": 2, "episode_title": "Ep",
         "missing_subtitles": [{"code2": "en"}], "sonarrSeriesId": 3, "sonarrEpisodeId": 12}]})
    mock_http.get(f"{BAZARR}/movies/wanted").respond(json=[{"title": "Film", "radarrId": 5,
                                                            "missing_subtitles": []}])
    out = await bazarr.bazarr_wanted_series(limit=10)
    assert out["count"] == 1 and out["wanted"][0]["episodeTitle"] == "Ep"
    assert s.calls.last.request.url.params["length"] == "10"
    assert (await bazarr.bazarr_wanted_movies())["wanted"] == [
        {"title": "Film", "missing_subtitles": [], "radarrId": 5}]


async def test_provider_searches(mock_http):
    m = mock_http.get(f"{BAZARR}/providers/movies").respond(json=[{"provider": "a"}])
    e = mock_http.get(f"{BAZARR}/providers/episodes").respond(json=[])
    assert await bazarr.bazarr_movie_subtitle_search(5) == [{"provider": "a"}]
    assert await bazarr.bazarr_episode_subtitle_search(12) == []
    assert m.calls.last.request.url.params["radarrid"] == "5"
    assert e.calls.last.request.url.params["episodeid"] == "12"


EP_ARGS = dict(language="en", hi=True, forced=False, provider="p", subtitle="s", original_format=False)


async def test_download_episode_resolves_series_id(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(json={"id": 12, "seriesId": 3})
    preview = await bazarr.bazarr_download_episode_subtitle(12, **EP_ARGS)
    assert preview["action"] == "preview"
    assert preview["params"]["seriesid"] == 3 and preview["params"]["hi"] == "True"
    route = mock_http.post(f"{BAZARR}/providers/episodes").respond(status_code=204)
    out = await bazarr.bazarr_download_episode_subtitle(12, confirm=True, **EP_ARGS)
    assert out["action"] == "downloaded"
    assert form(route)["seriesid"] == "3" and form(route)["episodeid"] == "12"


async def test_download_episode_sonarr_failure(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(status_code=404)
    out = await bazarr.bazarr_download_episode_subtitle(12, confirm=True, **EP_ARGS)
    assert out["action"] == "error" and "seriesId" in out["note"]


async def test_download_episode_http_error(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(json={"seriesId": 3})
    mock_http.post(f"{BAZARR}/providers/episodes").respond(status_code=500, text="nope")
    out = await bazarr.bazarr_download_episode_subtitle(12, confirm=True, **EP_ARGS)
    assert out == {**out, "action": "error", "status": 500, "body": "nope"}


EPISODE_SUBS = {"data": [{"subtitles": [
    {"code2": "en", "hi": False, "forced": False, "path": "/tv/S01E02.en.srt"},
    {"code2": "en", "hi": True, "forced": False, "path": "/tv/S01E02.en.hi.srt"},
]}]}


async def test_sync_episode_preview_resolves_path(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(json={"seriesId": 3})
    lookup = mock_http.get(f"{BAZARR}/episodes").respond(json=EPISODE_SUBS)
    out = await bazarr.bazarr_sync_episode_subtitle(12, hi=True, reference="a:0")
    assert out["action"] == "preview" and out["resolved_path"] == "/tv/S01E02.en.hi.srt"
    assert out["params"]["path"] == "/tv/S01E02.en.hi.srt" and out["params"]["reference"] == "a:0"
    params = lookup.calls.last.request.url.params
    assert params["episodeid[]"] == "12" and params["seriesid[]"] == "3"


async def test_sync_episode_confirm(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(json={"seriesId": 3})
    mock_http.get(f"{BAZARR}/episodes").respond(json=EPISODE_SUBS)
    route = mock_http.patch(f"{BAZARR}/subtitles").respond(content=b"")
    out = await bazarr.bazarr_sync_episode_subtitle(12, confirm=True)
    assert out["action"] == "synced"
    sent = form(route)
    assert sent["action"] == "sync" and sent["type"] == "episode" and sent["path"] == "/tv/S01E02.en.srt"


async def test_sync_episode_sonarr_failure(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(status_code=500)
    out = await bazarr.bazarr_sync_episode_subtitle(12, confirm=True)
    assert out["action"] == "error"


async def test_sync_episode_http_error(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(json={"seriesId": 3})
    mock_http.get(f"{BAZARR}/episodes").respond(json=EPISODE_SUBS)
    mock_http.patch(f"{BAZARR}/subtitles").respond(status_code=500, text="ffsubsync failed")
    out = await bazarr.bazarr_sync_episode_subtitle(12, confirm=True)
    assert out["action"] == "error" and out["body"] == "ffsubsync failed"


async def test_sync_movie_path_lookup_failure_stops_preview(mock_http):
    mock_http.get(f"{BAZARR}/movies").respond(status_code=500)
    out = await bazarr.bazarr_sync_movie_subtitle(5)
    assert out["action"] == "error" and out["resolved_path"] is None
    assert "path" not in out["params"]


async def test_sync_movie_no_matching_subtitle(mock_http):
    mock_http.get(f"{BAZARR}/movies").respond(json={"data": [{"subtitles": [{"code2": "fr", "path": "/x"}]}]})
    out = await bazarr.bazarr_sync_movie_subtitle(5)
    assert out["resolved_path"] is None


async def test_sync_movie_confirm_and_error(mock_http):
    mock_http.get(f"{BAZARR}/movies").respond(json=[{"subtitles": [
        {"code2": "en", "path": "/m/Film.en.srt"}]}])
    route = mock_http.patch(f"{BAZARR}/subtitles").respond(json={"ok": True})
    out = await bazarr.bazarr_sync_movie_subtitle(5, reference="a:1", max_offset_seconds=30, confirm=True)
    assert out["action"] == "synced"
    sent = form(route)
    assert sent["type"] == "movie" and sent["id"] == "5" and sent["max_offset_seconds"] == "30"
    assert sent["path"] == "/m/Film.en.srt" and sent["reference"] == "a:1"
    route.respond(status_code=400, text="bad")
    assert (await bazarr.bazarr_sync_movie_subtitle(5, confirm=True))["status"] == 400


async def test_unresolved_paths_never_sync(mock_http):
    mock_http.get(f"{SONARR}/episode/12").respond(json={"seriesId": 3})
    mock_http.get(f"{BAZARR}/episodes").respond(json={"data": []})
    mock_http.get(f"{BAZARR}/movies").respond(status_code=503)
    episode = await bazarr.bazarr_sync_episode_subtitle(12, confirm=True)
    movie = await bazarr.bazarr_sync_movie_subtitle(5, confirm=True)
    assert episode["action"] == movie["action"] == "error"
    assert all(c.request.method == "GET" for c in mock_http.calls)
