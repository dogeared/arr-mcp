import pytest

from tools.common import stack_diagnose_missing


@pytest.mark.parametrize("kind,app", [("episode", "sonarr"), ("movie", "radarr")])
async def test_missing_media_evidence(mock_http, kind, app):
    base = f"http://{app}.test/api/v3"
    mock_http.get(base + "/" + kind + "/1").respond(json={
        "id": 1, "hasFile": False, "monitored": True, "seriesId": 2, "seasonNumber": 3,
    })
    mock_http.get(base + "/series/2").respond(json={
        "monitored": True, "seasons": [{"seasonNumber": 3, "monitored": False}],
    })
    queue = mock_http.get(base + "/queue").respond(json=[{kind + "Id": 2, "id": 3}])
    mock_http.get(base + "/health").respond(json=[{"source": "DiskSpace", "message": "private"}])
    mock_http.get("http://prowlarr.test/api/v1/health").respond(status_code=503)
    out = await stack_diagnose_missing(kind, 1)
    assert not out["queueIds"] and "private" not in str(out)
    assert out["prowlarrHealth"] == "unavailable"
    assert ("season monitoring" in out["next"]) == (kind == "episode")
    assert queue.calls.last.request.url.params["include" + kind.title()] == "true"
    queue.respond(json=[{kind + "Id": 1, "id": 4}])
    queued = await stack_diagnose_missing(kind, 1)
    assert queued["queueIds"] == [4] and "queue" in queued["next"]
    assert all(call.request.method == "GET" for call in mock_http.calls)


@pytest.mark.parametrize("kind,app,fields,expected", [
    ("episode", "sonarr", {"airDateUtc": "2999-01-01T00:00:00Z"}, "not aired"),
    ("movie", "radarr", {"isAvailable": False}, "not yet available"),
    ("movie", "radarr", {"hasFile": True}, "indexing"),
    ("episode", "sonarr", {"monitored": False}, "monitoring"),
])
async def test_availability(mock_http, monkeypatch, kind, app, fields, expected):
    import config
    monkeypatch.setattr(config, "PROWLARR", None)
    base = f"http://{app}.test/api/v3"
    record = mock_http.get(base + "/" + kind + "/1").respond(json={"id": 1, **fields})
    mock_http.get(base + "/queue").respond(json=[])
    mock_http.get(base + "/health").respond(json=[])
    result = await stack_diagnose_missing(kind, 1)
    assert expected in result["next"] and result["prowlarrHealth"] == "not_configured"
    record.respond(status_code=404)
    assert (await stack_diagnose_missing(kind, 1))["status"] == "not_found"


async def test_unmonitored_series_takes_priority(mock_http, monkeypatch):
    import config
    monkeypatch.setattr(config, "PROWLARR", None)
    base = "http://sonarr.test/api/v3/"
    mock_http.get(base + "episode/1").respond(json={"id": 1, "seriesId": 2, "monitored": True, "seasonNumber": 3})
    mock_http.get(base + "series/2").respond(json={
        "monitored": False, "seasons": [{"seasonNumber": 3, "monitored": False}],
    })
    mock_http.get(base + "queue").respond(json=[])
    mock_http.get(base + "health").respond(json=[])
    assert "Check monitoring settings" in (await stack_diagnose_missing("episode", 1))["next"]
