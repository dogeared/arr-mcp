import datetime as dt

import pytest

import config
from tools import sonarr
from conftest import methods

BASE = "http://sonarr.test/api/v3"


async def test_series_filters_and_sorts(mock_http):
    mock_http.get(f"{BASE}/series").respond(json=[
        {"id": 2, "title": "zeta show"}, {"id": 1, "title": "Alpha Show"}, {"id": 3, "title": "Other"},
    ])
    out = await sonarr.sonarr_series(query="SHOW")
    assert [s["id"] for s in out] == [1, 2]


async def test_series_detail_season_breakdown(mock_http):
    mock_http.get(f"{BASE}/series/5").respond(json={
        "id": 5, "title": "S", "path": "/tv/S",
        "seasons": [{"seasonNumber": 1, "monitored": True,
                     "statistics": {"episodeFileCount": 2, "episodeCount": 3}}],
    })
    out = await sonarr.sonarr_series_detail(5)
    assert out["path"] == "/tv/S"
    assert out["seasons"] == [{"season": 1, "monitored": True, "have": 2, "total": 3}]


async def test_missing_episodes_only_aired_monitored_without_file(mock_http):
    past = "2020-01-01T00:00:00Z"
    future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    mock_http.get(f"{BASE}/episode").respond(json=[
        {"id": 1, "seasonNumber": 1, "episodeNumber": 2, "monitored": True, "hasFile": False, "airDateUtc": past},
        {"id": 2, "seasonNumber": 1, "episodeNumber": 1, "monitored": True, "hasFile": False, "airDateUtc": past},
        {"id": 3, "seasonNumber": 1, "episodeNumber": 3, "monitored": True, "hasFile": True, "airDateUtc": past},
        {"id": 4, "seasonNumber": 1, "episodeNumber": 4, "monitored": False, "hasFile": False, "airDateUtc": past},
        {"id": 5, "seasonNumber": 1, "episodeNumber": 5, "monitored": True, "hasFile": False, "airDateUtc": future},
        {"id": 6, "seasonNumber": 1, "episodeNumber": 6, "monitored": True, "hasFile": False, "airDateUtc": None},
    ])
    out = await sonarr.sonarr_missing_episodes(9)
    assert [e["episodeId"] for e in out] == [2, 1]
    assert out[0]["airDate"] == "2020-01-01"


async def test_search_episodes_posts_command(mock_http):
    route = mock_http.post(f"{BASE}/command").respond(json={"id": 42, "status": "queued"})
    assert await sonarr.sonarr_search_episodes([1, 2]) == {"commandId": 42, "status": "queued"}
    import json
    assert json.loads(route.calls.last.request.content) == {"name": "EpisodeSearch", "episodeIds": [1, 2]}


async def test_queue_only_stuck(mock_http):
    mock_http.get(f"{BASE}/queue").respond(json={"records": [
        {"id": 1, "status": "downloading"}, {"id": 2, "status": "warning"},
    ]})
    out = await sonarr.sonarr_queue(only_stuck=True)
    assert out["count"] == 1 and out["items"][0]["id"] == 2


async def test_grab_release_preview_sends_nothing(mock_http):
    out = await sonarr.sonarr_grab_release("guid-1", 3)
    assert out["action"] == "preview"
    assert mock_http.calls.call_count == 0


async def test_grab_release_confirm_posts(mock_http):
    route = mock_http.post(f"{BASE}/release").respond(json={"guid": "guid-1"})
    out = await sonarr.sonarr_grab_release("guid-1", 3, confirm=True)
    assert out["action"] == "grabbed" and route.called


@pytest.fixture
def series_7(mock_http):
    mock_http.get(f"{BASE}/series/7").respond(json={
        "id": 7, "title": "Show", "path": "/tv/Show", "statistics": {"episodeFileCount": 4},
    })
    return mock_http


async def test_delete_series_preview_does_not_delete(series_7):
    out = await sonarr.sonarr_delete_series(7, delete_files=True)
    assert out["action"] == "preview" and out["deleteFiles"] is True
    assert methods(series_7) == ["GET"]


async def test_delete_series_confirm_deletes(series_7):
    route = series_7.delete(f"{BASE}/series/7").respond(status_code=200)
    out = await sonarr.sonarr_delete_series(7, confirm=True)
    assert out["action"] == "deleted"
    assert route.calls.last.request.url.params["deleteFiles"] == "false"


async def test_delete_episode_files_preview_then_confirm(mock_http):
    mock_http.get(f"{BASE}/episodefile/11").respond(json={"id": 11, "relativePath": "S01E01.mkv", "size": 1024 ** 3})
    out = await sonarr.sonarr_delete_episode_files([11])
    assert out["action"] == "preview"
    assert "DELETE" not in methods(mock_http)


async def test_queue_remove_preview_then_confirm(mock_http):
    mock_http.get(f"{BASE}/queue").respond(json={"records": [{"id": 1, "title": "a"}, {"id": 2}]})
    preview = await sonarr.sonarr_queue_remove([1])
    assert preview["matched"] == 1 and "DELETE" not in methods(mock_http)
    route = mock_http.delete(f"{BASE}/queue/bulk").respond(status_code=200)
    await sonarr.sonarr_queue_remove([1], blocklist=False, confirm=True)
    assert route.calls.last.request.url.params["blocklist"] == "false"


async def test_unconfigured_sonarr_raises(monkeypatch):
    monkeypatch.setattr(config, "SONARR", None)
    with pytest.raises(ValueError, match="Sonarr is not configured"):
        await sonarr.sonarr_health()
