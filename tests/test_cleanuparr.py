import pytest

from tools.cleanuparr import cleanuparr_events


async def test_event_fields(mock_http, monkeypatch):
    monkeypatch.setenv("CLEANUPARR_URL", "http://c.test")
    monkeypatch.setenv("CLEANUPARR_API_KEY", "key")
    route = mock_http.get("http://c.test/api/events").respond(json={
        "page": 2, "totalCount": 2, "totalPages": 2,
        "items": [{"isDryRun": True, "message": "private", "strikeCount": 2}],
    })
    out = await cleanuparr_events(2, 1)
    req = route.calls.last.request
    assert req.headers["X-Api-Key"] == "key" and req.url.params["pageSize"] == "1"
    assert out["items"][0]["isDryRun"] and "private" not in str(out)
    assert out["page"] == 2 and out["items"][0]["strikeCount"] == 2
    with pytest.raises(ValueError):
        await cleanuparr_events(0)
    assert route.call_count == 1
