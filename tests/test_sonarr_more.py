"""Sonarr: blocklist, lookup, episode files, monitoring, edit/add, history, release profiles."""
import json

import pytest

from tools import sonarr

BASE = "http://sonarr.test/api/v3"


def body(route):
    return json.loads(route.calls.last.request.content)


async def test_simple_lists(mock_http):
    mock_http.get(f"{BASE}/health").respond(json=[])
    mock_http.get(f"{BASE}/qualityprofile").respond(json=[{"id": 1, "name": "HD"}])
    mock_http.get(f"{BASE}/rootfolder").respond(json=[{"id": 1, "path": "/tv", "freeSpace": 9}])
    mock_http.get(f"{BASE}/tag").respond(json=[{"id": 2, "label": "anime"}])
    mock_http.get(f"{BASE}/releaseprofile").respond(json=[{"id": 4}])
    assert await sonarr.sonarr_health() == []
    assert await sonarr.sonarr_quality_profiles() == [{"id": 1, "name": "HD"}]
    assert await sonarr.sonarr_root_folders() == [{"id": 1, "path": "/tv", "freeSpace": 9}]
    assert await sonarr.sonarr_tags() == [{"id": 2, "label": "anime"}]
    assert await sonarr.sonarr_release_profiles() == [{"id": 4}]


async def test_add_tag_and_search_season(mock_http):
    tag = mock_http.post(f"{BASE}/tag").respond(json={"id": 5, "label": "x"})
    assert await sonarr.sonarr_add_tag("x") == {"id": 5, "label": "x"}
    assert body(tag) == {"label": "x"}
    cmd = mock_http.post(f"{BASE}/command").respond(json={"id": 1, "status": "queued"})
    await sonarr.sonarr_search_season(3, 2)
    assert body(cmd) == {"name": "SeasonSearch", "seriesId": 3, "seasonNumber": 2}


async def test_blocklist_clear_deletes_series_entries(mock_http):
    get = mock_http.get(f"{BASE}/blocklist").respond(json={"records": [{"id": 1, "seriesId": 7}, {"id": 2, "seriesId": 7}]})
    delete = mock_http.delete(f"{BASE}/blocklist/bulk").respond(status_code=200)
    assert await sonarr.sonarr_blocklist_clear(7) == {"cleared": 2}
    assert get.calls.last.request.url.params["seriesIds"] == "7"
    assert json.loads(delete.calls.last.request.content) == {"ids": [1, 2]}


async def test_blocklist_clear_nothing_to_delete(mock_http):
    mock_http.get(f"{BASE}/blocklist").respond(json={"records": []})
    assert await sonarr.sonarr_blocklist_clear(7) == {"cleared": 0}
    assert mock_http.calls.call_count == 1


async def test_lookup(mock_http):
    mock_http.get(f"{BASE}/series/lookup").respond(json=[{"title": "Show", "year": 2020, "tvdbId": 9, "x": 1}])
    assert await sonarr.sonarr_lookup("show") == [{"title": "Show", "year": 2020, "tvdbId": 9}]


EPISODES = [
    {"id": 12, "seasonNumber": 1, "episodeNumber": 2, "title": "B", "monitored": True, "hasFile": True,
     "episodeFile": {"id": 120, "relativePath": "S01E02.mkv", "sceneName": "Show.S01E02.WEB",
                     "releaseGroup": "GRP", "size": 1024 ** 3,
                     "quality": {"quality": {"name": "WEBDL-1080p"}}}},
    {"id": 11, "seasonNumber": 1, "episodeNumber": 1, "title": "A", "monitored": True, "hasFile": False},
    {"id": 21, "seasonNumber": 2, "episodeNumber": 1, "title": "C", "monitored": False, "hasFile": False},
]


async def test_episode_files_inventory(mock_http):
    route = mock_http.get(f"{BASE}/episode").respond(json=EPISODES)
    out = await sonarr.sonarr_episode_files(3)
    assert [e["epId"] for e in out["episodes"]] == [11, 12, 21]
    e = out["episodes"][1]
    assert e["episodeFileId"] == 120 and e["quality"] == "WEBDL-1080p" and e["sizeGB"] == 1.0
    assert out["episodes"][0]["sizeGB"] is None
    assert route.calls.last.request.url.params["includeEpisodeFile"] == "true"
    assert (await sonarr.sonarr_episode_files(3, season=2))["count"] == 1


@pytest.mark.parametrize("confirm", [False, True])
@pytest.mark.parametrize("status, payload", [(404, {}), (200, []), (200, {"id": 2}), (200, {"id": 3, "path": "b"})])
async def test_unverified_file_stops_entire_batch(mock_http, confirm, status, payload):
    mock_http.get(f"{BASE}/episodefile/1").respond(json={"id": 1, "path": "/tv/a.mkv"})
    mock_http.get(f"{BASE}/episodefile/2").respond(status_code=status, json=payload)
    out = await sonarr.sonarr_delete_episode_files([1, 2], confirm=confirm)
    assert out["action"] == ("error" if confirm else "preview")
    assert out["unverifiedIds"] == [2] and out["count"] == 0
    assert [c.request.method for c in mock_http.calls] == ["GET", "GET"]


async def test_delete_verified_file_once(mock_http):
    mock_http.get(f"{BASE}/episodefile/1").respond(json={"id": 1, "path": "/tv/a.mkv"})
    route = mock_http.delete(f"{BASE}/episodefile/bulk").respond(status_code=200)
    preview = await sonarr.sonarr_delete_episode_files([1, 1])
    assert preview["count"] == 1 and not route.called
    out = await sonarr.sonarr_delete_episode_files([1, 1], confirm=True)
    assert out["action"] == "deleted" and out["count"] == 1
    assert body(route) == {"episodeFileIds": [1]}


@pytest.mark.parametrize("ids", [[], [0], [1, -1]])
async def test_invalid_file_ids(mock_http, ids):
    with pytest.raises(ValueError):
        await sonarr.sonarr_delete_episode_files(ids, confirm=True)
    assert not mock_http.calls


async def test_monitor_episodes(mock_http):
    route = mock_http.put(f"{BASE}/episode/monitor").respond(json=[])
    assert await sonarr.sonarr_monitor_episodes([1, 2], False) == {"updated": 2, "monitored": False}
    assert body(route) == {"episodeIds": [1, 2], "monitored": False}


SERIES = {"id": 3, "title": "Show", "path": "/tv/Show (2020) (2020)", "monitored": True,
          "qualityProfileId": 1, "seriesType": "standard",
          "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]}


@pytest.fixture
def series3(mock_http):
    mock_http.get(f"{BASE}/series/3").respond(json=json.loads(json.dumps(SERIES)))
    return mock_http


async def test_monitor_season(series3):
    route = series3.put(f"{BASE}/series/3").respond(json={})
    out = await sonarr.sonarr_monitor_season(3, 2, False)
    assert out["action"] == "updated"
    assert body(route)["seasons"][1] == {"seasonNumber": 2, "monitored": False}


async def test_monitor_missing_season(series3):
    out = await sonarr.sonarr_monitor_season(3, 9, False)
    assert out["action"] == "none"
    assert all(c.request.method == "GET" for c in series3.calls)


async def test_edit_series_preview(series3):
    out = await sonarr.sonarr_edit_series(3, monitored=True, series_type="anime", new_path="/tv/Show (2020)")
    assert out["action"] == "preview"
    assert out["changes"] == {
        "seriesType": {"from": "standard", "to": "anime"},
        "path": {"from": "/tv/Show (2020) (2020)", "to": "/tv/Show (2020)", "moveFiles": True},
    }


async def test_edit_series_move_uses_move_files(series3):
    route = series3.put(f"{BASE}/series/3").respond(json={**SERIES, "path": "/tv/Show (2020)"})
    out = await sonarr.sonarr_edit_series(3, new_path="/tv/Show (2020)", quality_profile_id=2,
                                          series_type="daily", monitored=False, confirm=True)
    assert out["action"] == "updated" and out["path"] == "/tv/Show (2020)"
    assert route.calls.last.request.url.params["moveFiles"] == "true"
    sent = body(route)
    assert sent["qualityProfileId"] == 2 and sent["seriesType"] == "daily" and sent["monitored"] is False


async def test_edit_series_without_move(series3):
    route = series3.put(f"{BASE}/series/3").respond(content=b"")
    out = await sonarr.sonarr_edit_series(3, monitored=False, confirm=True)
    assert "moveFiles" not in route.calls.last.request.url.params
    assert out["monitored"] is False


async def test_add_series_not_found(mock_http):
    mock_http.get(f"{BASE}/series/lookup").respond(json=[])
    assert (await sonarr.sonarr_add_series(1, 1, "/tv", confirm=True))["action"] == "none"


async def test_add_series_preview_then_confirm(mock_http):
    mock_http.get(f"{BASE}/series/lookup").respond(json=[{"title": "New", "year": 2024, "tvdbId": 5}])
    preview = await sonarr.sonarr_add_series(5, 1, "/tv", season_folder=False)
    assert preview["action"] == "preview" and preview["seasonFolder"] is False
    route = mock_http.post(f"{BASE}/series").respond(json={"id": 30, "title": "New", "year": 2024})
    out = await sonarr.sonarr_add_series(5, 1, "/tv", search_for_missing=True, confirm=True)
    assert out["action"] == "added"
    sent = body(route)
    assert sent["rootFolderPath"] == "/tv" and sent["addOptions"] == {"searchForMissingEpisodes": True}


async def test_interactive_search(mock_http):
    mock_http.get(f"{BASE}/release").respond(json=[{"title": "a", "guid": "a"}, {"title": "b", "guid": "b"}])
    out = await sonarr.sonarr_interactive_search(12, limit=1)
    assert out["count"] == 2 and len(out["releases"]) == 1


HIST = [{"date": "d", "eventType": "downloadFolderImported", "sourceTitle": "S", "episodeId": 12,
         "quality": {"quality": {"name": "HDTV-720p"}}}]


async def test_history(mock_http):
    mock_http.get(f"{BASE}/history").respond(json={"records": HIST})
    mock_http.get(f"{BASE}/history/series").respond(json=HIST * 2)
    assert (await sonarr.sonarr_history())["history"][0]["quality"] == "HDTV-720p"
    assert (await sonarr.sonarr_history(series_id=3, limit=1))["count"] == 1


async def test_add_release_profile_preview_then_confirm(mock_http):
    preview = await sonarr.sonarr_add_release_profile(must_not_contain=["BADGRP"], name="block")
    assert preview["action"] == "preview" and mock_http.calls.call_count == 0
    route = mock_http.post(f"{BASE}/releaseprofile").respond(json={"id": 8})
    out = await sonarr.sonarr_add_release_profile(must_not_contain=["BADGRP"], tag_ids=[2], confirm=True)
    assert out == {"action": "created", "id": 8, "profile": {"id": 8}}
    sent = body(route)
    assert sent["ignored"] == ["BADGRP"] and sent["tags"] == [2] and sent["enabled"] is True


@pytest.mark.parametrize("second", [[], [{"id": 1, "seriesId": 7}], [{"id": 2, "seriesId": 8}],
                                    [{"id": 2, "seriesId": 7}]])
async def test_clear_blocklist_verifies_every_page(mock_http, second):
    import httpx
    route = mock_http.get(f"{BASE}/blocklist").mock(side_effect=[
        httpx.Response(200, json={"records": rows, "totalRecords": 2, "pageSize": 1})
        for rows in ([{"id": 1, "seriesId": 7}], second)
    ])
    delete = mock_http.delete(f"{BASE}/blocklist/bulk").respond(status_code=200)
    if second == [{"id": 2, "seriesId": 7}]:
        assert await sonarr.sonarr_blocklist_clear(7) == {"cleared": 2}
        assert body(delete) == {"ids": [1, 2]}
    else:
        with pytest.raises(ValueError):
            await sonarr.sonarr_blocklist_clear(7)
        assert not delete.called
    assert [c.request.url.params["page"] for c in route.calls] == ["1", "2"]
    assert all(c.request.url.params["seriesIds"] == "7" for c in route.calls)


@pytest.mark.parametrize("data", [{}, {"records": [{"id": 1}]},
                                  {"records": [{"id": 1, "seriesId": 7}], "pageSize": 1}])
async def test_incomplete_blocklist_page(mock_http, data):
    mock_http.get(f"{BASE}/blocklist").respond(json=data)
    with pytest.raises(ValueError, match="Nothing cleared"):
        await sonarr.sonarr_blocklist_clear(7)
    assert len(mock_http.calls) == 1
