import config
from tools.config_check import stack_config_check


async def test_config_findings(mock_http, monkeypatch):
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"sonarr", "radarr", "bazarr"})
    monkeypatch.setitem(config.ALL_SERVICES, "radarr", None)
    monkeypatch.delenv("RADARR_API_KEY")
    mock_http.get("http://bazarr.test/api/system/status").respond(status_code=401)
    base = "http://sonarr.test/api/v3/"
    mock_http.get(base + "system/status").respond(json={})
    mock_http.get(base + "rootfolder").respond(json=[
        {"path": "/tv"}, {"path": "/tv/", "accessible": False}, {"path": "C:/TV"},
    ])
    mock_http.get(base + "series").respond(json=[
        {"path": "/tv/private"}, {"path": "/tv-old/private"}, {"path": "c:/tv/title"}, {},
    ])
    out = await stack_config_check()
    assert out["radarr"]["missing"] == ["RADARR_API_KEY"]
    assert out["bazarr"]["reason"] == "authentication_failed"
    assert out["sonarr"]["outsideRoots"] == out["sonarr"]["unknownItemPaths"] == 1
    assert out["sonarr"]["duplicateRoots"] == out["sonarr"]["inaccessibleRoots"] == 1
    assert "private" not in str(out) and "sonarr.test" not in str(out)


async def test_path_check_outage(mock_http, monkeypatch):
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"radarr"})
    mock_http.get("http://radarr.test/api/v3/system/status").respond(json={})
    mock_http.get("http://radarr.test/api/v3/rootfolder").respond(status_code=403)
    assert (await stack_config_check())["radarr"]["pathCheck"] == "unavailable"


async def test_disabled_and_unreachable_skip_libraries(mock_http, monkeypatch):
    monkeypatch.setattr(config, "MCP_ENABLED_SERVICES", {"radarr", "sonarr"})
    monkeypatch.setattr(config, "MCP_DISABLED_TOOLS", {"sonarr_series"})
    mock_http.get("http://radarr.test/api/v3/system/status").respond(status_code=503)
    mock_http.get("http://sonarr.test/api/v3/system/status").respond(json={})
    out = await stack_config_check()
    assert out["radarr"]["status"] == "DOWN"
    assert out["sonarr"]["pathCheck"] == "disabled"
    assert len(mock_http.calls) == 2
