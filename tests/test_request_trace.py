import pytest

import config
from tools.common import stack_trace_request

URL = "http://jellyseerr.test/api/v1/request/1"


@pytest.mark.parametrize("kind,app,path,key", [
    ("movie", "radarr", "movie", "tmdbId"), ("tv", "sonarr", "series", "tvdbId"),
])
async def test_trace_matches_only_external_ids(mock_http, kind, app, path, key):
    mock_http.get(URL).respond(json={"type": kind, "requestedBy": "private", "is4k": True,
                                     "media": {key: 5, "status4k": 3, "status": 1}})
    base = f"http://{app}.test/api/v3"
    mock_http.get(f"{base}/{path}").respond(json=[
        {"id": 6, key: 5, "title": "Film"}, {"id": 7, key: 9, "title": "Film"},
    ])
    mock_http.get(f"{base}/queue").respond(json=[
        {"id": 3, path + "Id": 7}, {"id": 4, path + "Id": 6, "trackedDownloadState": "importBlocked"},
    ])
    route = mock_http.get("http://jellyfin.test/Items").respond(json={"Items": [
        {"Id": "a", "ProviderIds": {key[:4].title(): "5"}}, {"Id": "b", "ProviderIds": {}},
    ]})
    out = await stack_trace_request(1)
    assert out["mediaStatus"] == 3 and "private" not in str(out)
    assert [x["id"] for x in out["library"]] == [6]
    assert out["queueCount"] == 1 and out["queue"][0]["id"] == 4
    assert [x["id"] for x in out["jellyfin"]] == ["a"]
    assert route.calls.last.request.url.params["Fields"] == "ProviderIds"


async def test_trace_partial_failure(mock_http, monkeypatch):
    mock_http.get(URL).respond(json={"type": "movie", "media": {"tmdbId": 7}})
    mock_http.get("http://radarr.test/api/v3/movie").respond(status_code=503)
    monkeypatch.setattr(config, "JELLYFIN", None)
    out = await stack_trace_request(1)
    assert out["library"] == "unavailable" and out["jellyfin"] == "not_configured"


async def test_missing_external_id_never_matches_unidentified_items(mock_http):
    mock_http.get(URL).respond(json={"type": "tv", "media": {}})
    assert (await stack_trace_request(1))["library"] == "missing_external_id"
    assert len(mock_http.calls) == 1


async def test_jellyfin_match_after_first_page(mock_http, monkeypatch):
    import httpx
    monkeypatch.setattr(config, "RADARR", None)
    mock_http.get(URL).respond(json={"type": "movie", "media": {"tmdbId": 8}})
    route = mock_http.get("http://jellyfin.test/Items").mock(side_effect=[
        httpx.Response(200, json={"TotalRecordCount": 2, "Items": [{"Id": "other"}]}),
        httpx.Response(200, json={"TotalRecordCount": 2, "Items": [{"Id": "yes", "ProviderIds": {"Tmdb": "8"}}]}),
    ])
    assert (await stack_trace_request(1))["jellyfin"][0]["id"] == "yes"
    assert route.calls.last.request.url.params["StartIndex"] == "1"


async def test_jellyfin_scan_limit_never_claims_absence(mock_http, monkeypatch):
    monkeypatch.setattr(config, "RADARR", None)
    mock_http.get(URL).respond(json={"type": "movie", "media": {"tmdbId": 8}})
    mock_http.get("http://jellyfin.test/Items").respond(json={"Items": [{"Id": "other"}]})
    assert (await stack_trace_request(1))["jellyfin"] == "incomplete"
