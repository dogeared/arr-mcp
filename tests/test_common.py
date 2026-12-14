import httpx

import config
from tools.common import _brief_release, _brief_series, _is_stuck, _require, stack_health
from version import __version__

import pytest


def test_require_raises_when_unconfigured():
    with pytest.raises(ValueError, match="Sonarr is not configured"):
        _require(None, "Sonarr")


def test_brief_series():
    s = {"id": 3, "title": "Show", "year": 2020, "monitored": True, "status": "continuing",
         "statistics": {"episodeFileCount": 5, "episodeCount": 10, "percentOfEpisodes": 50.0}}
    assert _brief_series(s) == {"id": 3, "title": "Show", "year": 2020, "monitored": True,
                                "status": "continuing", "have": 5, "total": 10,
                                "percentOfEpisodes": 50.0}


def test_brief_series_tolerates_missing_statistics():
    assert _brief_series({"id": 1, "statistics": None})["have"] is None


@pytest.mark.parametrize("item,stuck", [
    ({"status": "failed"}, True),
    ({"status": "warning"}, True),
    ({"trackedDownloadStatus": "error"}, True),
    ({"status": "downloading", "trackedDownloadStatus": "ok"}, False),
])
def test_is_stuck(item, stuck):
    assert _is_stuck(item) is stuck


def test_brief_release_converts_size_and_truncates_rejections():
    r = {"title": "R", "size": 3 * 1024 ** 3, "quality": {"quality": {"name": "WEBDL-1080p", "resolution": 1080}},
         "rejected": 1, "rejections": ["a", "b", "c", "d"], "guid": "g", "indexerId": 7}
    b = _brief_release(r)
    assert b["sizeGB"] == 3.0
    assert b["quality"] == "WEBDL-1080p"
    assert b["rejected"] is True
    assert b["rejections"] == ["a", "b", "c"]


async def test_stack_health_reports_each_service(mock_http, monkeypatch):
    monkeypatch.setattr(config, "ALL_SERVICES", {
        "sonarr": config.SONARR, "radarr": config.RADARR, "bazarr": None,
    })
    mock_http.get("http://sonarr.test/api/v3/system/status").respond(json={})
    mock_http.get("http://radarr.test/api/v3/system/status").mock(side_effect=httpx.ConnectError("x"))
    assert await stack_health() == {
        "arr_mcp_version": __version__, "sonarr": "up", "radarr": "DOWN", "bazarr": "not_configured",
    }


def test_version_is_semver():
    import re
    assert re.fullmatch(r"\d+\.\d+\.\d+(?:[-+].+)?", __version__)


@pytest.mark.parametrize("data,rows", [
    ({"records": [1, 2]}, [1, 2]), ({"records": None}, []), ([3], [3]), (None, []), ({}, []),
])
def test_records_handles_list_and_envelope(data, rows):
    from tools.common import _records
    assert _records(data) == rows


async def test_health_details(mock_http, monkeypatch):
    monkeypatch.setattr(config, "ALL_SERVICES", {
        "sonarr": config.SONARR, "radarr": config.RADARR, "bazarr": None,
    })
    mock_http.get("http://sonarr.test/api/v3/system/status").respond(status_code=401, text="secret")
    mock_http.get("http://radarr.test/api/v3/system/status").respond(json={})
    result = await stack_health(detailed=True)
    assert result["sonarr"]["reason"] == "authentication_failed" and "secret" not in str(result)
    assert result["radarr"]["latency_ms"] >= 0 and result["radarr"]["status"] == "up"
    assert result["bazarr"] == {"status": "not_configured"}


async def test_health_concurrent_and_deadline(monkeypatch):
    import asyncio
    from tools import common
    started = asyncio.Event()

    async def fast(path):
        await started.wait()

    async def slow(path):
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(config, "ALL_SERVICES", {"first": config.SONARR, "second": config.RADARR})
    monkeypatch.setattr(config.SONARR, "get", fast)
    monkeypatch.setattr(config.RADARR, "get", slow)
    monkeypatch.setattr(common, "HEALTH_TIMEOUT", 0.1)
    result = await stack_health(detailed=True)
    assert result["first"]["status"] == "up"
    assert result["second"]["reason"] == "timeout"
