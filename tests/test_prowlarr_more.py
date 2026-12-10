"""Prowlarr: health, test-all, enable/disable, detail, search."""
import json

from tools import prowlarr

BASE = "http://prowlarr.test/api/v1"


async def test_health(mock_http):
    mock_http.get(f"{BASE}/health").respond(json=[{"source": "IndexerStatusCheck"}])
    assert await prowlarr.prowlarr_health() == [{"source": "IndexerStatusCheck"}]


async def test_test_indexers_reports_failures(mock_http):
    mock_http.get(f"{BASE}/indexer").respond(json=[{"id": 1, "name": "Good"}, {"id": 2, "name": "Dead"}])
    route = mock_http.post(f"{BASE}/indexer/testall").respond(json=[
        {"id": 1, "isValid": True, "validationFailures": []},
        {"id": 2, "isValid": False, "validationFailures": [{"errorMessage": " Cloudflare "}, {"propertyName": ""}]},
        {"id": 3, "isValid": False},
    ])
    out = await prowlarr.prowlarr_test_indexers()
    assert out["tested"] == 3 and out["failing"] == 2
    assert out["results"][1] == {"id": 2, "name": "Dead", "ok": False, "errors": ["Cloudflare"]}
    assert out["results"][2]["name"] == 3
    assert route.calls.last.request.content == b""


async def test_set_indexer_flips_enable(mock_http):
    mock_http.get(f"{BASE}/indexer/2").respond(json={"id": 2, "name": "Dead", "enable": True, "fields": []})
    route = mock_http.put(f"{BASE}/indexer/2").respond(json={"id": 2, "name": "Dead", "enable": False})
    out = await prowlarr.prowlarr_set_indexer(2, False)
    assert out == {"id": 2, "name": "Dead", "enable": False, "action": "disabled"}
    assert json.loads(route.calls.last.request.content)["enable"] is False


async def test_set_indexer_empty_put_response(mock_http):
    mock_http.get(f"{BASE}/indexer/2").respond(json={"id": 2, "name": "X", "enable": False})
    mock_http.put(f"{BASE}/indexer/2").respond(content=b"")
    out = await prowlarr.prowlarr_set_indexer(2, True)
    assert out["action"] == "enabled" and out["enable"] is True


async def test_indexer_detail_flattens_fields(mock_http):
    mock_http.get(f"{BASE}/indexer/4").respond(json={
        "id": 4, "name": "I", "enable": True, "protocol": "torrent", "priority": 25,
        "fields": [{"name": "baseUrl", "value": "https://x"}, {"value": "orphan"}],
    })
    out = await prowlarr.prowlarr_indexer_detail(4)
    assert out["fields"] == {"baseUrl": "https://x"} and out["priority"] == 25


async def test_search_brief_and_limited(mock_http):
    route = mock_http.get(f"{BASE}/search").respond(json=[
        {"title": "a", "indexer": "I", "size": 1024 ** 3, "seeders": 5, "protocol": "torrent", "guid": "g1"},
        {"title": "b"},
    ])
    out = await prowlarr.prowlarr_search("thing", limit=1)
    assert out == {"count": 1, "results": [{"title": "a", "indexer": "I", "sizeGB": 1.0, "seeders": 5,
                                            "protocol": "torrent", "guid": "g1"}]}
    assert route.calls.last.request.url.params["query"] == "thing"
