from tools import jellyseerr, prowlarr
from conftest import methods

PROWLARR = "http://prowlarr.test/api/v1"
JELLYSEERR = "http://jellyseerr.test/api/v1"


async def test_prowlarr_indexers_brief(mock_http):
    mock_http.get(f"{PROWLARR}/indexer").respond(json=[
        {"id": 1, "name": "A", "enable": True, "protocol": "torrent", "priority": 25, "fields": [1, 2]},
    ])
    assert await prowlarr.prowlarr_indexers() == [
        {"id": 1, "name": "A", "enable": True, "protocol": "torrent", "priority": 25}
    ]


async def test_prowlarr_delete_indexer_preview_and_confirm(mock_http):
    mock_http.get(f"{PROWLARR}/indexer/4").respond(json={"id": 4, "name": "Dead"})
    preview = await prowlarr.prowlarr_delete_indexer(4)
    assert preview == {"id": 4, "name": "Dead", "action": "preview",
                       "note": "Nothing deleted. Re-call with confirm=True to delete this indexer."}
    assert methods(mock_http) == ["GET"]
    mock_http.delete(f"{PROWLARR}/indexer/4").respond(status_code=200)
    out = await prowlarr.prowlarr_delete_indexer(4, confirm=True)
    assert out["action"] == "deleted" and out["deleteHttpStatus"] == 200


async def test_jellyseerr_requests_passes_filter(mock_http):
    route = mock_http.get(f"{JELLYSEERR}/request").respond(json={"results": []})
    await jellyseerr.jellyseerr_requests(filter="pending", take=5)
    params = route.calls.last.request.url.params
    assert params["filter"] == "pending" and params["take"] == "5"


async def test_jellyseerr_update_request_rejects_unknown_action(mock_http):
    out = await jellyseerr.jellyseerr_update_request(1, "nuke", confirm=True)
    assert out["action"] == "error" and mock_http.calls.call_count == 0


async def test_jellyseerr_update_request_preview_then_confirm(mock_http):
    preview = await jellyseerr.jellyseerr_update_request(1, "Approve")
    assert preview["action"] == "preview" and mock_http.calls.call_count == 0
    route = mock_http.post(f"{JELLYSEERR}/request/1/approve").respond(json={"id": 1})
    out = await jellyseerr.jellyseerr_update_request(1, "approve", confirm=True)
    assert out["action"] == "approve" and route.called


async def test_jellyseerr_delete_request_preview_then_confirm(mock_http):
    assert (await jellyseerr.jellyseerr_delete_request(3))["action"] == "preview"
    assert mock_http.calls.call_count == 0
    mock_http.delete(f"{JELLYSEERR}/request/3").respond(status_code=204)
    assert (await jellyseerr.jellyseerr_delete_request(3, confirm=True))["deleteHttpStatus"] == 204


async def test_jellyseerr_media_search_brief(mock_http):
    mock_http.get(f"{JELLYSEERR}/search").respond(json={"results": [
        {"id": 10, "mediaType": "tv", "name": "Show", "firstAirDate": "2019-05-01",
         "mediaInfo": {"status": 5}},
    ]})
    out = await jellyseerr.jellyseerr_media_search("show")
    assert out["results"][0] == {"title": "Show", "mediaType": "tv", "tmdbId": 10,
                                 "year": "2019", "status": 5}


async def test_jellyseerr_media_search_bare_list(mock_http):
    mock_http.get(f"{JELLYSEERR}/search").respond(json=[{"id": 7, "title": "Film"}])
    out = await jellyseerr.jellyseerr_media_search("film")
    assert out["count"] == 1 and out["results"][0]["tmdbId"] == 7
