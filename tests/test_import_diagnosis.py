import pytest

from tools.common import stack_diagnose_import


@pytest.mark.parametrize("app", ["sonarr", "radarr"])
async def test_matches_download_history(mock_http, app):
    base = f"http://{app}.test/api/v3"
    mock_http.get(base + "/queue").respond(json=[{
        "id": 7, "downloadId": "x", "trackedDownloadState": "importBlocked",
        "statusMessages": [{"messages": ["Permission denied"]}],
    }])
    history = mock_http.get(base + "/history").respond(json={"records": [
        {"eventType": "grabbed", "downloadId": "x", "data": "private"},
        {"eventType": "downloadFailed", "downloadId": "y"},
    ]})
    out = await stack_diagnose_import(app, 7)
    assert history.calls.last.request.url.params["downloadId"] == "x"
    assert out["messages"] == ["Permission denied"] and "permissions" in out["next"]
    assert len(out["history"]) == 1 and "private" not in str(out)
    assert all(c.request.method == "GET" for c in mock_http.calls)


async def test_no_history_lookup_for_unidentified_job(mock_http):
    mock_http.get("http://sonarr.test/api/v3/queue").respond(json=[
        {"id": 1, "trackedDownloadState": "importPending"}])
    assert "pending" in (await stack_diagnose_import("sonarr", 1))["next"]
    assert (await stack_diagnose_import("sonarr", 2))["status"] == "not_in_queue"
    assert len(mock_http.calls) == 2


async def test_pending_warning_and_partial_outage(mock_http):
    base = "http://radarr.test/api/v3"
    mock_http.get(base + "/queue").respond(json=[{
        "id": 1, "downloadId": "abc", "trackedDownloadState": "importPending",
        "trackedDownloadStatus": "warning", "statusMessages": [{"messages": ["File missing"]}],
    }])
    history = mock_http.get(base + "/history").respond(status_code=503)
    result = await stack_diagnose_import("radarr", 1)
    assert result["history"] == "unavailable" and "path mappings" in result["next"]
    history.respond(json=[{"movieId": 7, "downloadId": "abc", "data": {"reason": "missing"}}])
    event = (await stack_diagnose_import("radarr", 1))["history"][0]
    assert event["movieId"] == 7 and event["message"] == "missing"
