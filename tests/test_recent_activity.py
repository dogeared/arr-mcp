import pytest

import config
from tools.recent_activity import stack_recent_activity


async def test_timeline(mock_http, monkeypatch):
    monkeypatch.setenv("CLEANUPARR_URL", "http://cleanup.test")
    monkeypatch.setenv("CLEANUPARR_API_KEY", "key")
    monkeypatch.setitem(config.EXTRA_SERVICES, "cleanuparr", True)
    mock_http.get("http://cleanup.test/api/events").respond(json={
        "page": 1, "totalPages": 1, "totalCount": 1, "items": [
            {"timestamp": "2026-01-02T00:00:00", "isDryRun": True, "eventType": "cleanup"},
        ],
    })
    mock_http.get("http://sonarr.test/api/v3/history").respond(json={"records": [
        {"date": "2026-01-02T01:00:00+02:00", "eventType": "grabbed", "data": "private"},
        {"date": "bad"},
    ]})
    mock_http.get("http://radarr.test/api/v3/history").respond(status_code=503)
    result = await stack_recent_activity(2)
    assert [row["event"] for row in result["items"]] == ["cleanup", "grabbed"]
    assert result["items"][0]["isDryRun"] and "private" not in str(result)
    assert result["sources"] == {"sonarr": "partial", "radarr": "unavailable", "cleanuparr": "ok"}


async def test_disabled_sources(mock_http, monkeypatch):
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"sonarr"})
    monkeypatch.setattr(config, "MCP_DISABLED_TOOLS", {"sonarr_history"})
    assert (await stack_recent_activity())["items"] == []
    with pytest.raises(ValueError):
        await stack_recent_activity(101)
    assert not mock_http.calls


async def test_global_limit_and_server_overflow(mock_http, monkeypatch):
    monkeypatch.setitem(config.EXTRA_SERVICES, "cleanuparr", False)
    for service, day in (("sonarr", "01"), ("radarr", "02")):
        mock_http.get(f"http://{service}.test/api/v3/history").respond(json=[
            {"date": f"2026-01-{day}T00:00:00Z"}, {"date": "2025-12-31T00:00:00Z"},
        ])
    result = await stack_recent_activity(1)
    assert result["sources"] == {"sonarr": "ok", "radarr": "ok", "cleanuparr": "not_configured"}
    assert [row["source"] for row in result["items"]] == ["radarr"]
