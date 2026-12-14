import pytest

from tools.tautulli import tautulli_activity


async def test_private_activity(mock_http, monkeypatch):
    monkeypatch.setenv("TAUTULLI_URL", "http://t.test")
    monkeypatch.setenv("TAUTULLI_API_KEY", "key")
    route = mock_http.get("http://t.test/api/v2/").respond(json={"response": {
        "result": "success", "data": {"stream_count": 2, "sessions": [{"user": "private"}]},
    }})
    out = await tautulli_activity()
    assert out["stream_count"] == 2 and "private" not in str(out)
    req = route.calls.last.request
    assert req.headers["X-Api-Key"] == "key" and req.url.query == b"cmd=get_activity"
    route.respond(json={"response": {"result": "error", "message": "secret"}})
    with pytest.raises(ValueError, match="unavailable"):
        await tautulli_activity()
    route.respond(json={"response": {"result": "success", "data": {}}})
    assert (await tautulli_activity())["status"] == "unavailable"
