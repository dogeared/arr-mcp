import config
from tools.storage import stack_storage


async def test_storage_does_not_sum_shared_roots(mock_http):
    for name in ("sonarr", "radarr"):
        mock_http.get(f"http://{name}.test/api/v3/rootfolder").respond(json=[
            {"path": "/tv", "freeSpace": 50, "unmappedFolders": ["private"]},
            {"path": "/hd", "freeSpace": 50},
        ])
    mock_http.get("http://sonarr.test/api/v3/series").respond(json=[{"statistics": {"sizeOnDisk": 12}}, {}])
    mock_http.get("http://radarr.test/api/v3/movie").respond(json=[{"sizeOnDisk": 3}, {"sizeOnDisk": 5}])
    result = await stack_storage()
    assert result["sonarr"]["itemsWithoutSize"] == 1
    assert result["sonarr"]["knownLibraryBytes"] == 12
    assert result["radarr"]["knownLibraryBytes"] == 8
    assert [r["freeSpace"] for r in result["radarr"]["roots"]] == [50, 50]
    assert "private" not in str(result)


async def test_storage_outage(mock_http, monkeypatch):
    monkeypatch.setattr(config, "RADARR", None)
    mock_http.get("http://sonarr.test/api/v3/rootfolder").respond(status_code=503)
    result = await stack_storage()
    assert result["sonarr"]["status"] == "unavailable"
    assert result["radarr"]["status"] == "not_configured"


async def test_storage_partial_failure(mock_http):
    mock_http.get("http://radarr.test/api/v3/rootfolder").respond(status_code=401)
    mock_http.get("http://sonarr.test/api/v3/rootfolder").respond(json=[{}])
    mock_http.get("http://sonarr.test/api/v3/series").respond(json=[None])
    result = await stack_storage()
    assert result["radarr"]["reason"] == "authentication"
    assert result["sonarr"]["status"] == "invalid_response"
