import httpx
import pytest

import config
from tools.download_diagnosis import stack_diagnose_download


@pytest.fixture
def job(mock_http, monkeypatch):
    for app in ("NZBGET", "SABNZBD", "QBITTORRENT"):
        monkeypatch.setenv(app + "_URL", "http://client.test")
        for key in ("USERNAME", "PASSWORD", "API_KEY"):
            monkeypatch.setenv(app + "_" + key, "private")
    return mock_http.get("http://sonarr.test/api/v3/queue").respond(json=[{"id": 1, "downloadId": "ABC"}])


async def test_nzbget_parameter_match(mock_http, job):
    mock_http.post("http://client.test/jsonrpc").respond(json={"result": [{
        "NZBID": 9, "Parameters": [{"Name": "drone", "Value": "ABC"}, {"Value": "private"}],
        "Status": "PAUSED", "NZBName": "private",
    }]})
    out = await stack_diagnose_download("sonarr", 1, "nzbget")
    assert "pause" in out["next"] and "private" not in str(out)
    job.respond(json=[{"id": 1, "downloadId": "9"}])
    assert (await stack_diagnose_download("sonarr", 1, "nzbget"))["status"] == "no_match_in_window"


async def test_sab_history(mock_http, job):
    mock_http.post("http://client.test/api").mock(side_effect=[
        httpx.Response(200, json={"queue": {"slots": [{"nzo_id": "other"}]}}),
        httpx.Response(200, json={"history": {"slots": [{"nzo_id": "ABC", "status": "Failed"}]}}),
    ])
    out = await stack_diagnose_download("sonarr", 1, "sabnzbd")
    assert out["evidence"]["view"] == "history" and "failure" in out["next"]
    assert all(b"nzo_ids=ABC" in c.request.content for c in mock_http.calls if c.request.method == "POST")


async def test_torrent_stall(mock_http, job):
    base = "http://client.test/api/v2/"
    mock_http.post(base + "auth/login").respond(text="Ok.")
    route = mock_http.get(base + "torrents/info").respond(json=[{"hash": "abc", "state": "stalledDL", "num_seeds": 0}])
    mock_http.post(base + "auth/logout").respond(status_code=204)
    assert "seeds" in (await stack_diagnose_download("sonarr", 1, "qbittorrent"))["next"]
    assert route.calls.last.request.url.params["hashes"] == "abc"
    route.respond(json=[{"hash": "abc", "state": "stalledUP"}])
    assert "import" in (await stack_diagnose_download("sonarr", 1, "qbittorrent"))["next"]


async def test_skip_client(mock_http, job, monkeypatch):
    job.respond(json=[{"id": 1}])
    assert (await stack_diagnose_download("sonarr", 1, "sabnzbd"))["status"] == "no_download_id"
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"sonarr"})
    with pytest.raises(ValueError, match="disabled"):
        await stack_diagnose_download("sonarr", 1, "sabnzbd")
    assert len(mock_http.calls) == 1


@pytest.mark.parametrize("state,expected", [("FAILURE/HEALTH", "failure"), ("DELETED/DUPE", "duplicate")])
async def test_nzbget_failure_history(mock_http, job, state, expected):
    import json
    job.respond(json=[{"id": 1, "downloadId": "42"}])
    route = mock_http.post("http://client.test/jsonrpc").mock(side_effect=[
        httpx.Response(200, json={"result": []}),
        httpx.Response(200, json={"result": [{"ID": 42, "NZBID": 10, "Status": state, "Log": "private"}]}),
    ])
    out = await stack_diagnose_download("sonarr", 1, "nzbget")
    assert json.loads(route.calls.last.request.content)["method"] == "history"
    assert expected in out["next"] and "private" not in str(out)


async def test_wrong_protocol_and_missing_credentials(mock_http, job, monkeypatch):
    job.respond(json=[{"id": 1, "downloadId": "ABC", "protocol": "usenet"}])
    assert (await stack_diagnose_download("sonarr", 1, "qbittorrent"))["status"] == "protocol_mismatch"
    monkeypatch.delenv("SABNZBD_API_KEY")
    assert (await stack_diagnose_download("sonarr", 1, "sabnzbd"))["status"] == "client_not_configured"
    assert len(mock_http.calls) == 2


async def test_client_outage_and_missing_queue_entry(mock_http, job, monkeypatch):
    assert (await stack_diagnose_download("sonarr", 2, "sabnzbd"))["status"] == "queue_entry_not_seen"
    mock_http.post("http://client.test/api").respond(status_code=503)
    assert (await stack_diagnose_download("sonarr", 1, "sabnzbd"))["status"] == "client_unavailable"
    monkeypatch.setattr(config, "MCP_DISABLED_TOOLS", {"sabnzbd_jobs"})
    with pytest.raises(ValueError, match="disabled"):
        await stack_diagnose_download("sonarr", 1, "sabnzbd")
    assert job.call_count == 2
