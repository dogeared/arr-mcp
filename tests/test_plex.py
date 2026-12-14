import pytest

from tools.plex import plex_sessions


async def test_session_projection(mock_http, monkeypatch):
    monkeypatch.setenv("PLEX_TOKEN", "private")
    monkeypatch.setenv("PLEX_URL", "http://plex.test/base/")
    route = mock_http.get("http://plex.test/base/status/sessions").respond(json={"MediaContainer": {
        "Metadata": [{"title": "Example", "Player": {"state": "buffering", "address": "private"},
                      "TranscodeSession": {"videoDecision": "transcode"}, "User": {"title": "private"}}, {}],
    }})
    out = await plex_sessions(1)
    req = route.calls.last.request
    assert req.headers["x-plex-token"] == "private" and req.headers["accept"] == "application/json"
    assert not req.url.query and "private" not in str(out)
    assert out["count"] == 2 and len(out["items"]) == 1
    assert out["items"][0]["videoDecision"] == "transcode"
    route.respond(json={"MediaContainer": {"size": 0}})
    assert await plex_sessions() == {"count": 0, "items": []}
    with pytest.raises(ValueError):
        await plex_sessions(0)


async def test_plex_not_configured(monkeypatch):
    monkeypatch.delenv("PLEX_TOKEN", raising=False)
    with pytest.raises(ValueError, match="PLEX_TOKEN"):
        await plex_sessions()
