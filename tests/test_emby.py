import pytest

from tools.emby import emby_sessions


async def test_active_sessions_only(mock_http, monkeypatch):
    monkeypatch.setenv("EMBY_API_KEY", "private")
    monkeypatch.setenv("EMBY_URL", "http://emby.test/")
    route = mock_http.get("http://emby.test/emby/Sessions").respond(json=[
        {"UserName": "private"}, {"NowPlayingItem": {"Name": "Example", "Path": "private"},
        "PlayState": {"IsPaused": True}, "TranscodingInfo": {"TranscodeReasons": ["VideoCodecNotSupported"]}},
        {"NowPlayingItem": {"Name": "Other"}},
    ])
    out = await emby_sessions(1)
    assert route.calls.last.request.headers["x-emby-token"] == "private"
    assert "private" not in str(out) and out["count"] == 2 and len(out["items"]) == 1
    assert out["items"][0]["paused"] and out["items"][0]["reasons"] == ["VideoCodecNotSupported"]
    with pytest.raises(ValueError):
        await emby_sessions(-1)


async def test_emby_suffix_and_missing_key(mock_http, monkeypatch):
    monkeypatch.setenv("EMBY_URL", "http://emby.test/emby/")
    monkeypatch.delenv("EMBY_API_KEY", raising=False)
    with pytest.raises(ValueError, match="not configured"):
        await emby_sessions()
    monkeypatch.setenv("EMBY_API_KEY", "key")
    mock_http.get("http://emby.test/emby/Sessions").respond(json=[])
    assert (await emby_sessions())["count"] == 0
