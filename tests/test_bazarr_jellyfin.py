from tools import bazarr, jellyfin


async def test_bazarr_status_uses_bazarr_header(mock_http):
    route = mock_http.get("http://bazarr.test/api/system/status").respond(json={"data": {"bazarr_version": "1"}})
    await bazarr.bazarr_status()
    assert route.calls.last.request.headers["X-API-KEY"] == "bazarr-key"


async def test_bazarr_download_preview_sends_nothing(mock_http):
    out = await bazarr.bazarr_download_movie_subtitle(
        radarr_id=1, language="en", hi=False, forced=False,
        provider="opensubtitles", subtitle="abc", original_format=False,
    )
    assert out["action"] == "preview"
    assert out["params"]["hi"] == "False"  # Bazarr wants capitalized booleans
    assert mock_http.calls.call_count == 0


async def test_bazarr_download_confirm_posts_form(mock_http):
    route = mock_http.post("http://bazarr.test/api/providers/movies").respond(status_code=204)
    out = await bazarr.bazarr_download_movie_subtitle(
        radarr_id=1, language="en", hi=False, forced=False,
        provider="opensubtitles", subtitle="abc", original_format=False, confirm=True,
    )
    assert out["action"] == "downloaded"
    assert route.calls.last.request.headers["content-type"].startswith("application/x-www-form-urlencoded")


async def test_bazarr_download_http_error_is_reported_not_raised(mock_http):
    mock_http.post("http://bazarr.test/api/providers/movies").respond(status_code=500, text="boom")
    out = await bazarr.bazarr_download_movie_subtitle(
        radarr_id=1, language="en", hi=False, forced=False,
        provider="p", subtitle="s", original_format=False, confirm=True,
    )
    assert out["action"] == "error" and out["status"] == 500 and out["body"] == "boom"


async def test_jellyfin_sessions_only_playing(mock_http):
    route = mock_http.get("http://jellyfin.test/Sessions").respond(json=[
        {"UserName": "idle"},
        {"UserName": "u", "Client": "Web", "DeviceName": "TV", "PlayMethod": "DirectPlay",
         "NowPlayingItem": {"Name": "Ep", "Type": "Episode", "ParentIndexNumber": 1,
                            "IndexNumber": 2, "SeriesName": "Show"}},
    ])
    out = await jellyfin.jellyfin_sessions()
    assert route.calls.last.request.headers["Authorization"] == 'MediaBrowser Token="jellyfin-key"'
    assert "X-Emby-Token" not in route.calls.last.request.headers
    sessions = out.get("sessions", out)
    assert len(sessions) == 1
    assert sessions[0]["item"] == {"name": "Ep", "type": "Episode", "season": 1, "episode": 2, "series": "Show"}
