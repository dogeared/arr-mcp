"""Radarr: read helpers, movie-file swap, interactive search, edit/add, history, DV avoidance."""
import json

import pytest

from tools import radarr

BASE = "http://radarr.test/api/v3"


def body(route):
    return json.loads(route.calls.last.request.content)


async def test_health_and_simple_lists(mock_http):
    mock_http.get(f"{BASE}/health").respond(json=[{"type": "warning"}])
    mock_http.get(f"{BASE}/qualityprofile").respond(json=[{"id": 1, "name": "HD", "items": []}])
    mock_http.get(f"{BASE}/rootfolder").respond(json=[{"id": 1, "path": "/movies", "freeSpace": 5, "x": 1}])
    mock_http.get(f"{BASE}/tag").respond(json=[{"id": 3, "label": "kids"}])
    assert await radarr.radarr_health() == [{"type": "warning"}]
    assert await radarr.radarr_quality_profiles() == [{"id": 1, "name": "HD"}]
    assert await radarr.radarr_root_folders() == [{"id": 1, "path": "/movies", "freeSpace": 5}]
    assert await radarr.radarr_tags() == [{"id": 3, "label": "kids"}]


async def test_movies_query_filter_sorted(mock_http):
    mock_http.get(f"{BASE}/movie").respond(json=[
        {"id": 1, "title": "b Film"}, {"id": 2, "title": "A Film"}, {"id": 3, "title": "Other"},
    ])
    assert [m["id"] for m in await radarr.radarr_movies(query="film")] == [2, 1]


async def test_search_movies_and_add_tag(mock_http):
    cmd = mock_http.post(f"{BASE}/command").respond(json={"id": 7, "status": "queued"})
    tag = mock_http.post(f"{BASE}/tag").respond(json={"id": 9, "label": "x"})
    assert await radarr.radarr_search_movies([1]) == {"commandId": 7, "status": "queued"}
    assert body(cmd) == {"name": "MoviesSearch", "movieIds": [1]}
    assert await radarr.radarr_add_tag("x") == {"id": 9, "label": "x"}
    assert body(tag) == {"label": "x"}


async def test_queue_brief(mock_http):
    mock_http.get(f"{BASE}/queue").respond(json={"records": [
        {"id": 1, "status": "downloading"}, {"id": 2, "trackedDownloadStatus": "warning"}]})
    assert (await radarr.radarr_queue())["count"] == 2
    assert (await radarr.radarr_queue(only_stuck=True))["items"][0]["id"] == 2


MOVIE = {"id": 5, "title": "Film", "year": 2001, "hasFile": True, "monitored": True,
         "path": "/movies/Film", "qualityProfileId": 1,
         "movieFile": {"id": 50, "relativePath": "Film.mkv", "size": 2 * 1024 ** 3,
                       "quality": {"quality": {"name": "Remux-1080p"}}}}


@pytest.fixture
def movie5(mock_http):
    mock_http.get(f"{BASE}/movie/5").respond(json=MOVIE)
    mock_http.get(f"{BASE}/queue").respond(json={"records": [
        {"movieId": 5, "title": "Film.WEB", "trackedDownloadState": "importPending"},
        {"movie": {"id": 6}, "title": "Other"},
    ]})
    return mock_http


async def test_delete_moviefile_preview(movie5):
    out = await radarr.radarr_delete_moviefile(5)
    assert out["action"] == "preview" and out["fileId"] == 50
    assert out["quality"] == "Remux-1080p" and out["sizeGB"] == 2.0
    assert out["pendingInQueue"] == [{"title": "Film.WEB", "state": "importPending", "status": None}]
    assert all(c.request.method == "GET" for c in movie5.calls)


async def test_delete_moviefile_confirm_triggers_import(movie5):
    movie5.delete(f"{BASE}/moviefile/50").respond(status_code=200)
    cmd = movie5.post(f"{BASE}/command").respond(json={"id": 1, "status": "queued"})
    out = await radarr.radarr_delete_moviefile(5, confirm=True)
    assert out["action"] == "deleted" and out["importTriggered"] == {"commandId": 1, "status": "queued"}
    assert body(cmd) == {"name": "RefreshMonitoredDownloads"}


async def test_delete_moviefile_import_failure_is_reported(movie5):
    movie5.delete(f"{BASE}/moviefile/50").respond(status_code=200)
    movie5.post(f"{BASE}/command").respond(status_code=500)
    out = await radarr.radarr_delete_moviefile(5, confirm=True)
    assert "error" in out["importTriggered"]


async def test_delete_moviefile_without_import(movie5):
    movie5.delete(f"{BASE}/moviefile/50").respond(status_code=200)
    out = await radarr.radarr_delete_moviefile(5, confirm=True, trigger_import=False)
    assert "importTriggered" not in out


async def test_delete_moviefile_no_file(mock_http):
    mock_http.get(f"{BASE}/movie/5").respond(json={"id": 5, "title": "Film", "hasFile": False})
    mock_http.get(f"{BASE}/queue").respond(json=[])
    out = await radarr.radarr_delete_moviefile(5, confirm=True)
    assert out["action"] == "none"


async def test_interactive_search_filters_and_limits(mock_http):
    def rel(q, title):
        return {"title": title, "quality": {"quality": {"name": q}}, "guid": title, "indexerId": 1}
    mock_http.get(f"{BASE}/release").respond(json=[rel("Bluray-1080p", "a"), rel("WEBDL-2160p", "b"),
                                                   rel("WEBDL-1080p", "c")])
    out = await radarr.radarr_interactive_search(5, quality="1080p", limit=1)
    assert out["count"] == 2 and [r["guid"] for r in out["releases"]] == ["a"]


async def test_grab_release_confirm(mock_http):
    route = mock_http.post(f"{BASE}/release").respond(json=[])
    out = await radarr.radarr_grab_release("g", 2, confirm=True, title="T")
    assert out["action"] == "grabbed" and out["result"] == {"ok": True}
    assert body(route) == {"guid": "g", "indexerId": 2}


async def test_movie_detail(movie5):
    out = await radarr.radarr_movie_detail(5)
    assert out["quality"] == "Remux-1080p" and out["sizeGB"] == 2.0 and out["path"] == "/movies/Film"


async def test_edit_movie_preview_only_lists_real_changes(movie5):
    out = await radarr.radarr_edit_movie(5, monitored=True, quality_profile_id=4)
    assert out["action"] == "preview"
    assert out["changes"] == {"qualityProfileId": {"from": 1, "to": 4}}


async def test_edit_movie_confirm_puts_full_object(movie5):
    route = movie5.put(f"{BASE}/movie/5").respond(json={**MOVIE, "monitored": False})
    out = await radarr.radarr_edit_movie(5, monitored=False, confirm=True)
    assert out["action"] == "updated" and out["monitored"] is False
    sent = body(route)
    assert sent["monitored"] is False and sent["title"] == "Film"


async def test_edit_movie_confirm_with_empty_response(movie5):
    movie5.put(f"{BASE}/movie/5").respond(content=b"")
    out = await radarr.radarr_edit_movie(5, quality_profile_id=2, confirm=True)
    assert out["qualityProfileId"] == 2


async def test_add_movie_not_found(mock_http):
    mock_http.get(f"{BASE}/movie/lookup").respond(json=[])
    out = await radarr.radarr_add_movie(1, 1, "/movies", confirm=True)
    assert out["action"] == "none"


async def test_add_movie_preview_then_confirm(mock_http):
    lookup = mock_http.get(f"{BASE}/movie/lookup").respond(json=[{"title": "New", "year": 2024, "tmdbId": 99}])
    preview = await radarr.radarr_add_movie(99, 3, "/movies", search_for_movie=True)
    assert preview["action"] == "preview" and preview["title"] == "New"
    assert lookup.calls.last.request.url.params["term"] == "tmdb:99"
    add = mock_http.post(f"{BASE}/movie").respond(json={"id": 11, "title": "New", "year": 2024})
    out = await radarr.radarr_add_movie(99, 3, "/movies", search_for_movie=True, confirm=True)
    assert out == {"action": "added", "id": 11, "title": "New", "year": 2024}
    sent = body(add)
    assert sent["qualityProfileId"] == 3 and sent["rootFolderPath"] == "/movies"
    assert sent["addOptions"] == {"searchForMovie": True}


async def test_queue_remove_confirm(mock_http):
    mock_http.get(f"{BASE}/queue").respond(json={"records": [{"id": 5}]})
    route = mock_http.delete(f"{BASE}/queue/bulk").respond(status_code=200)
    out = await radarr.radarr_queue_remove([5], remove_from_client=False, confirm=True)
    assert out["action"] == "removed"
    assert route.calls.last.request.url.params["removeFromClient"] == "false"
    assert json.loads(route.calls.last.request.content) == {"ids": [5]}


HIST = [{"date": "2026-01-01", "eventType": "grabbed", "sourceTitle": "Film.WEB", "movieId": 5,
         "quality": {"quality": {"name": "WEBDL-1080p"}}}]


async def test_history_global_and_per_movie(mock_http):
    g = mock_http.get(f"{BASE}/history").respond(json={"records": HIST * 3})
    mock_http.get(f"{BASE}/history/movie").respond(json=HIST)
    out = await radarr.radarr_history(limit=2)
    assert out["count"] == 2 and out["history"][0]["quality"] == "WEBDL-1080p"
    assert g.calls.last.request.url.params["sortDirection"] == "descending"
    assert (await radarr.radarr_history(movie_id=5))["count"] == 1


async def test_custom_formats_list(mock_http):
    mock_http.get(f"{BASE}/customformat").respond(json=[{"id": 1, "name": "x"}])
    assert await radarr.radarr_custom_formats() == [{"id": 1, "name": "x"}]


PROFILES = [
    {"id": 1, "name": "HD", "formatItems": [{"format": 7, "score": 0}]},
    {"id": 2, "name": "UHD", "formatItems": [{"format": 7, "score": -10000}]},
]


async def test_dv_avoidance_preview_with_existing_format(mock_http):
    mock_http.get(f"{BASE}/customformat").respond(json=[{"id": 7, "name": "Dolby Vision"}])
    mock_http.get(f"{BASE}/qualityprofile").respond(json=PROFILES)
    out = await radarr.radarr_custom_formats(apply_dv_avoidance=True)
    assert out["action"] == "preview" and out["customFormat"] == "Dolby Vision"
    assert out["profileChanges"] == [{"profile": "HD", "from": 0, "to": -10000}]


async def test_dv_avoidance_apply_creates_format_and_updates_profiles(mock_http):
    mock_http.get(f"{BASE}/customformat").respond(json=[])
    mock_http.get(f"{BASE}/qualityprofile").respond(json=[{"id": 1, "name": "HD", "formatItems": []}])
    create = mock_http.post(f"{BASE}/customformat").respond(json={"id": 8, "name": "Dolby Vision"})
    put = mock_http.put(f"{BASE}/qualityprofile/1").respond(json={})
    preview = await radarr.radarr_custom_formats(apply_dv_avoidance=True)
    assert preview["customFormat"] == "Dolby Vision (will be created)"
    out = await radarr.radarr_custom_formats(apply_dv_avoidance=True, dv_score=-500, confirm=True)
    assert out == {"action": "applied", "customFormat": "Dolby Vision", "created": True,
                   "score": -500, "profilesUpdated": ["HD"]}
    assert body(create)["specifications"][0]["implementation"] == "ReleaseTitleSpecification"
    assert body(put)["formatItems"] == [{"format": 8, "name": "Dolby Vision", "score": -500}]


async def test_dv_avoidance_apply_updates_existing_score(mock_http):
    mock_http.get(f"{BASE}/customformat").respond(json=[{"id": 7, "name": "dolby vision"}])
    mock_http.get(f"{BASE}/qualityprofile").respond(json=[PROFILES[0]])
    put = mock_http.put(f"{BASE}/qualityprofile/1").respond(json={})
    out = await radarr.radarr_custom_formats(apply_dv_avoidance=True, confirm=True)
    assert out["created"] is False
    assert body(put)["formatItems"] == [{"format": 7, "score": -10000}]


async def test_dv_avoidance_only_writes_previewed_profiles(mock_http):
    mock_http.get(f"{BASE}/customformat").respond(json=[{"id": 7, "name": "Dolby Vision"}])
    mock_http.get(f"{BASE}/qualityprofile").respond(json=PROFILES)
    mock_http.put(f"{BASE}/qualityprofile/1").respond(json={})
    unchanged = mock_http.put(f"{BASE}/qualityprofile/2").respond(json={})
    out = await radarr.radarr_custom_formats(apply_dv_avoidance=True, confirm=True)
    assert not unchanged.called
    assert out["profilesUpdated"] == ["HD"]


async def test_replacement_survives_confirmation(movie5):
    preview = await radarr.radarr_delete_moviefile(5)
    movie5.get(f"{BASE}/movie/5").respond(json={**MOVIE, "movieFile": {"id": 51}})
    out = await radarr.radarr_delete_moviefile(5, confirm=True, expected_file_id=preview["fileId"])
    assert out["action"] == "error" and out["fileId"] == 51
    assert all(c.request.method == "GET" for c in movie5.calls)


async def test_confirm_specific_file(movie5):
    route = movie5.delete(f"{BASE}/moviefile/50").respond(status_code=200)
    out = await radarr.radarr_delete_moviefile(5, True, False, expected_file_id=50)
    assert route.call_count == 1 and out["action"] == "deleted"


async def test_missing_file_after_preview(movie5):
    preview = await radarr.radarr_delete_moviefile(5, expected_file_id=49)
    assert preview["action"] == "preview" and preview["fileId"] == 50
    movie5.get(f"{BASE}/movie/5").respond(json={**MOVIE, "hasFile": False})
    out = await radarr.radarr_delete_moviefile(5, confirm=True, expected_file_id=50)
    assert out["action"] == "none"
    assert all(c.request.method == "GET" for c in movie5.calls)
