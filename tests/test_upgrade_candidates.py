import pytest

from tools.upgrade_candidates import stack_upgrade_candidates


async def test_targets_and_blockers(mock_http):
    base = "http://radarr.test/api/v3/"
    mock_http.get(base + "qualityprofile").respond(json=[{"id": 1, "cutoffFormatScore": 0, "upgradeAllowed": False}])
    movie = {"hasFile": True, "qualityProfileId": 1, "monitored": False}
    mock_http.get(base + "movie").respond(json=[
        {**movie, "id": 3, "movieFile": {"qualityCutoffNotMet": True}},
        {**movie, "id": 2, "movieFile": {"qualityCutoffNotMet": False, "customFormatScore": -1}},
        {**movie, "id": 4, "movieFile": {"qualityCutoffNotMet": False, "customFormatScore": 0}},
        {**movie, "id": 7}, {"hasFile": False},
    ])
    result = await stack_upgrade_candidates()
    assert result["checked"] == 4 and len(result["items"]) == 2 and result["indeterminate"] == 1
    assert result["items"][0]["belowScoreCutoff"]
    assert result["items"][0]["blockers"] == ["unmonitored", "upgrades_disabled"]
    assert (await stack_upgrade_candidates(offset=1))["items"][0]["id"] == 3


async def test_bad_limit(mock_http):
    with pytest.raises(ValueError):
        await stack_upgrade_candidates(0)
    assert not mock_http.calls


async def test_named_file_scores_and_paging(mock_http, monkeypatch):
    import config
    from arr_client import Arr
    monkeypatch.setattr(config, "RADARR_INSTANCES", {"hd": Arr("http://hd.test", "key")})
    base = "http://hd.test/api/v3/"
    mock_http.get(base + "qualityprofile").respond(json=[{"id": 1, "cutoffFormatScore": 5, "upgradeAllowed": True}])
    mock_http.get(base + "movie").respond(json=[
        {"id": i, "hasFile": True, "movieFileId": i + 10, "qualityProfileId": 1} for i in (1, 2)
    ])
    route = mock_http.get(base + "moviefile").respond(json=[
        {"id": 11, "movieId": 1, "customFormatScore": 5, "qualityCutoffNotMet": False},
        {"id": 12, "movieId": 2, "customFormatScore": 3, "qualityCutoffNotMet": False},
    ])
    first = await stack_upgrade_candidates(limit=1, instance="hd")
    assert first["items"] == [] and first["nextOffset"] == 1
    assert route.calls.last.request.url.params["movieFileIds"] == "11"
    assert (await stack_upgrade_candidates(offset=1, instance="hd"))["items"][0]["score"] == 3
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"sonarr"})
    with pytest.raises(ValueError, match="disabled"):
        await stack_upgrade_candidates(instance="hd")
